# Runbook Retrieval Architecture: Recommendations

Research date: 2026-11-16. Scope: retrieval for a local, read-only AI SRE copilot over a few hundred Confluence-exported runbooks, running on a Windows 11 laptop with no paid API dependence.

## 1. Summary recommendation

Start simple. The corpus is small (a few hundred pages, likely a few thousand chunks), so a single local file holding heading-aware chunks, a BM25 index (SQLite FTS5) and metadata is enough for v1. Let the frontier model drive search: expose a search tool that accepts several queries at once and returns chunks with citations, plus a tool that returns a full runbook page, and let the model reformulate and re-query. Do not put a retrieval layer between the model and the runbooks that decides for it.

Add dense embeddings (bge-m3 as the default, Qwen3-Embedding-0.6B as the alternative to compare) only when an evaluation on real past incidents shows lexical misses on paraphrased alert text. When you add them, fuse with BM25 using RRF, not a score blend. Add a cross-encoder reranker (bge-reranker-v2-m3 by default) only if top-k precision is still poor after hybrid search.

Key guardrails:
- Chunk on headings and keep code blocks and tables intact. Prepend page title, heading path, service and environment to each chunk before indexing.
- Store `last_modified` and the Confluence URL on every chunk. Annotate staleness in results; do not hard-filter by it.
- Treat service and environment as boosts or annotations, not hard filters, so the model keeps room to reason about adjacent services.
- Build a small eval set from real incidents before choosing between BM25, hybrid, and reranked. Do not tune on queries that already work.

## 2. Ranked options

### 2a. Retrieval strategy (ranked)

| Rank | Option | Use when | Pros | Cons |
|---|---|---|---|---|
| 1 | Heading-aware chunks + BM25 (SQLite FTS5) + metadata columns, plus exact grep over exported Markdown as fallback | v1, now | Zero extra dependencies, exact matches for error codes, service names, hostnames, versions; trivial to debug; works offline | Misses paraphrase ("pods falling over" vs "CrashLoopBackOff") |
| 2 | Option 1 + dense vectors (bge-m3) in the same SQLite file via sqlite-vec, fused with RRF | Eval shows paraphrase misses | One file, no server; keeps everything in one place | sqlite-vec is pre-v1 and its search is brute-force in the stable release (fine below ~100k vectors) |
| 3 | Option 2 with LanceDB as the store (native FTS + hybrid + RRF) | You want a managed embedded store with built-in hybrid | Hybrid search, RRF, linear and MRR rerankers are built in, Python-first | Windows install not verified in sources; another dependency |
| 4 | Qdrant (local or server) with sparse BM25 + dense, RRF or DBSF, payload indexes | You expect the corpus or team to grow, or need strong filtered search | Mature hybrid query API, prefetch, RRF with tunable weights, DBSF option, payload filtering | More operational weight than the corpus needs; Windows and embedded-mode details not verified in sources |
| 5 | Chroma | Quick prototyping only | Simplest API | Sources here do not show native BM25 or hybrid; not the first choice for a hybrid stack |

Rule of thumb: options 1 to 2 cover this corpus. Move to 3 or 4 only if the corpus grows past a few thousand pages, or you need multi-tenant filtering.

### 2b. Embedding models (local, ranked for this use)

| Rank | Model | License | Context | Notes |
|---|---|---|---|---|
| 1 | bge-m3 | MIT | 8192 tokens | Dense, sparse (BM25-like weights at no extra cost) and ColBERT multi-vector in one model; 100+ languages. Hugging Face card recommends hybrid retrieval followed by reranking. Strong default for mixed prose and identifiers. |
| 2 | Qwen3-Embedding-0.6B | Apache-2.0 | 32K tokens | MTEB multilingual mean 64.33 (card). Matryoshka dims 32 to 1024. Queries need an "Instruct: {task} / Query: {query}" prefix; documents do not. Good when you want a small model with long context. |
| 3 | nomic-embed-text (v1.5 or v2) | Apache-2.0 (per guides) | 512 to 8192 depending on version | Fast and small, easy in Ollama. Weaker on multilingual; fine for English runbooks. Verify the exact version and prefixes on its model page. |

Larger Qwen3-Embedding variants (4B, 8B) score higher but need much more memory; treat them as optional on a GPU-equipped laptop only.

Run locally on Windows CPU via FastEmbed (ONNX Runtime, no PyTorch, default model BAAI/bge-small-en-v1.5, 384-dim) or via Ollama (`/api/embed`). Confirm that the model you want is in FastEmbed's supported list before relying on it. Neither path was verified on Windows in the sources.

### 2c. Rerankers (ranked)

| Rank | Model | License | Notes |
|---|---|---|---|
| 1 | bge-reranker-v2-m3 | Apache-2.0 | Default open self-hosted choice in 2026 roundups. About 0.6B parameters. Runs on CPU, slower than embeddings. Its model card gives no numeric MIRACL/BEIR results in text. |
| 2 | Qwen3-Reranker-0.6B | Apache-2.0 | Roughly tied with bge-reranker-v2-m3 at 0.6B on BEIR in Jina's run (56.28 vs 56.51 nDCG@10), with 32K context. Qwen3-Reranker-4B is clearly better (61.16 in the same run) but needs a GPU. |
| Avoid | jina-reranker-v2-base-multilingual | CC-BY-NC-4.0 | Non-commercial license. Do not use if there is any chance this becomes commercial. |

Reranking is the last step to add. The Anthropic result below shows the largest gain came from reranking, but that setup used a large candidate pool (150 to 20).

## 3. Chunking and context (concrete)

1. Split each Confluence page on Markdown headings into sections. A section that exceeds about 400 tokens is split on sub-headings. Keep fenced code blocks, tables, and lists whole. Source: header-aware approach in [premai 2026 chunking guide](https://blog.premai.io/rag-chunking-strategies-the-2026-benchmark-guide) and [MDKeyChunker preprint](https://arxiv.org/pdf/2603.23533) (small evaluation: 30 queries, 18 documents).
2. Parent-child: index child chunks of about 200 to 400 tokens for search; return the parent section (or the whole page for short pages) for the model to read. LangChain's ParentDocumentRetriever implements this pattern. LlamaIndex's example uses 128-token leaves and 512-token parents as a starting point. Tune on your own eval set.
3. Prepend context to each chunk before indexing: page title, heading path, service, environment, last_modified. This is the cheap version of Anthropic's contextual retrieval (no LLM call per chunk).
4. Full contextual retrieval (an LLM writes a 50 to 100 token context per chunk) is an optional upgrade. Anthropic reports the largest gains from it, but it costs one generation per chunk and may be slow locally. Consider it only if step 3 misses in the eval.

Anthropic's reported numbers (top-20 chunk retrieval failure rate, on their own corpora, using Gemini embeddings and a reranker): embeddings only 5.7%; embeddings plus contextual BM25 2.9% (49% reduction); plus reranking 1.9% (67% reduction, reranker picking top 20 from top 150). These do not transfer directly to your corpus, but they show that BM25 alongside dense retrieval, and reranking, both help. Source: [Anthropic, Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval).

## 4. Hybrid search and fusion

- Use RRF (Reciprocal Rank Fusion) as the default. It fuses ranks, so you avoid normalizing BM25 and cosine scores against each other. LanceDB's RRF uses `1 / (rank + K)`. Qdrant's default RRF constant is k=2 (tunable from v1.16.0). Sources: [LanceDB RRF](https://docs.lancedb.com/reranking/rrf), [Qdrant hybrid queries](https://qdrant.tech/documentation/search/hybrid-queries/).
- Use weighted or linear blends only after you have an eval set to tune weights on.
- Practitioner evidence: on technical text with identifiers, versions and error codes, BM25 often matches or beats dense retrieval, and hybrid is the usual 2025-2026 default. The gain depends on the corpus; test it on yours. Sources: [tianpan, Hybrid Search in Production](https://tianpan.co/blog/2026-04-12-hybrid-search-production-bm25-dense-embeddings), [tianpan, decision framework](https://tianpan.co/blog/2026-04-17-hybrid-retrieval-architecture-beyond-embeddings). These are practitioner posts, not controlled studies.

## 5. Query handling for alert text

Alert text is question-unlike and identifier-heavy. Recommended approach, in order of cost:

1. No extra model: the frontier agent rewrites the query itself. Expose the search tool so it accepts a list of queries. Ask the model to send 2 to 4 variants: exact identifiers (service, namespace, error code like 502, alert name), symptom paraphrase, and likely root-cause terms. Union results with RRF.
2. Deterministic entity extraction: pull service names, namespaces, status codes, and pod or alert names with regex, and add them as a lexical query.
3. HyDE (generate a hypothetical runbook answer and embed it): optional. Evidence is mixed. Gate it behind a low-confidence check. HyDE tends to help when documents are answer-shaped (manuals, runbooks), which fits this corpus, but it adds an LLM call. Source for mixed results: [arXiv 2609.05637](https://huggingface.co/papers/2609.05637) is a 2026 preprint whose abstract concludes rewriting helps mainly through complementary coverage, with cost-aware routing capturing much of the benefit. Read it before adopting HyDE. DMQR-RAG (multi-query rewriting) is another reference: [arXiv 2411.13154](https://pdf.arxiv.org/pdf/2411.13154).

## 6. Do you need a vector index at all?

- Claude Code's own team reportedly moved from RAG to agentic search for code and found it better, because code changes constantly and grep works on structure. This is second-hand (Boris Cherny quotes in secondary coverage). Sources: [besthub summary](https://www.besthub.dev/articles/why-claude-code-and-cursor-abandoned-vector-databases-for-agentic-retrieval-9dad68e8f191), [jacar.es](https://jacar.es/en/code-agents-without-vector-search/).
- For heterogeneous prose (runbooks), one source says a vector index still wins over grep. This is the case for keeping a vector option, not for building one first.
- Recommendation: keep an exact grep tool over the exported Markdown from day one (cheap, exact, freshest), plus BM25 search. Add dense search only if the eval shows misses that grep and BM25 cannot reach.

## 7. Metadata and freshness

- Store per chunk: `page_id`, `title`, `heading_path`, `service`, `env`, `team`, `last_modified`, `confluence_url`, `content_hash`.
- Derive `service` and `env` from page labels and titles, and verify them on a sample. Wrong metadata is worse than none.
- Sync from Confluence on a schedule (or on demand), and re-index only changed pages using the content hash.
- Annotate results: "last edited 14 months ago" or "page marked deprecated" should appear in the citation. Let the model decide whether to trust it.
- Filtering: use metadata as boosts (rank same-service pages higher) and as annotations. Hard-filter only on explicit user input.

## 8. Windows notes

- Python `sqlite3` with FTS5 should work out of the box on Windows (standard CPython builds); verify with `SELECT fts5(...)` on your machine. Not sourced.
- FastEmbed and ONNX Runtime avoid PyTorch, which keeps the install light on CPU-only laptops. Not verified on Windows in the sources; test onnxruntime wheel install first.
- Ollama runs on Windows; use `/api/embed` (the current endpoint). Pin model names and digests.
- sqlite-vec's Python package installs via pip and its project page claims Windows support; test loading the extension.
- Keep the index in a folder under the user profile with a short path to avoid long-path issues.

## 9. Risks

- Stale runbooks ranking high because they are well-written and lexically strong. Mitigate with freshness annotation and an eval check for stale-hit rate.
- Confluence export losing tables, macros, or code formatting. Mitigate by checking a sample of exports against the source page.
- Metadata errors (wrong service or env) causing the model to trust the wrong runbook. Mitigate with spot checks and boosts rather than hard filters.
- Over-reliance on retrieval: the model stops reading source runbooks in full. Mitigate by always returning the parent section and by having a read-whole-page tool.
- Pre-v1 dependencies (sqlite-vec) or unverified Windows installs (LanceDB, Qdrant local). Mitigate by isolating the store behind one interface.
- Model-license drift: jina-reranker-v2-multilingual is non-commercial; check each model's card before adoption.
- Benchmark numbers in this report come from blogs and vendor sources, and many differ in setup. Trust only results from your own eval.

## 10. Evaluation plan

1. Build 40 to 80 queries from real past incidents and alert texts. For each, label the runbook section(s) that should be cited. Include failure cases and queries phrased in the alert's own words.
2. Metrics: recall@5 and recall@20 at the section level, MRR, stale-hit rate (share of top-5 results older than a threshold or marked deprecated), and citation accuracy (cited section actually supports the claim).
3. Compare, in order: (a) BM25 only, (b) grep plus BM25, (c) BM25 plus bge-m3 dense with RRF, (d) (c) plus bge-reranker-v2-m3 on top 50, (e) Qwen3-Embedding-0.6B in place of bge-m3.
4. Measure latency on the laptop; target under 1 second for search, excluding the model's own reasoning.
5. Stop adding components when the marginal gain on recall@5 is under about 3 points.

## 11. Start simple, upgrade when X

| Stage | Build | Upgrade trigger |
|---|---|---|
| 0 (now) | Markdown export, heading-aware chunks with context prefix, SQLite FTS5 BM25, grep tool, read-page tool, multi-query tool | Ready to use |
| 1 | Add bge-m3 embeddings in the same SQLite file via sqlite-vec, RRF fusion | Eval shows paraphrase misses (recall@5 gap on alert-text queries) |
| 2 | Add bge-reranker-v2-m3 over top 50 | Top-5 precision poor even with recall@20 good |
| 3 | Move the store to LanceDB or Qdrant | Corpus over a few thousand pages, or filtering needs outgrow SQL |
| 4 | Contextual retrieval (LLM-written chunk context) | Chunks lack enough context and step 0 misses on eval |

## Sources

- Anthropic, Contextual Retrieval: https://www.anthropic.com/news/contextual-retrieval
- Anthropic cookbook, contextual embeddings: https://platform.claude.com/cookbook/capabilities-contextual-embeddings-guide
- BGE-M3 model card (MIT, 8192 tokens, dense/sparse/ColBERT): https://huggingface.co/BAAI/bge-m3
- Qwen3-Embedding-0.6B model card (Apache-2.0, 32K, MRL, instruct prefix): https://huggingface.co/Qwen/Qwen3-Embedding-0.6B
- Qwen3 Embedding technical report: https://arxiv.org/pdf/2506.05176
- bge-reranker-v2-m3 model card (Apache-2.0): https://huggingface.co/BAAI/bge-reranker-v2-m3
- Jina reranker v2 multilingual model card (CC-BY-NC-4.0): https://huggingface.co/jinaai/jina-reranker-v2-base-multilingual
- Jina Reranker v3 post (BEIR comparison of bge-reranker-v2-m3 and Qwen3-Reranker): https://cms.jina.ai/jina-reranker-v3-0-6b-listwise-reranker-for-sota-multilingual-retrieval/
- Querit-Reranker preprint (per-dataset BEIR, competitor paper): https://arxiv.org/pdf/2606.19037
- Qwen3-Reranker-8B model card: https://huggingface.co/Qwen/Qwen3-Reranker-8B
- sqlite-vec project (pre-v1, Apache-2.0/MIT, Windows claim): https://github.com/asg017/sqlite-vec
- LanceDB hybrid search docs: https://lancedb.com/docs/search/hybrid-search
- LanceDB RRF reranker docs: https://docs.lancedb.com/reranking/rrf
- Qdrant hybrid queries docs (RRF, DBSF, BM25 full-text index): https://qdrant.tech/documentation/search/hybrid-queries/
- Chroma getting started: https://docs.trychroma.com/docs/overview/getting-started
- FastEmbed on Qdrant (ONNX, CPU, no PyTorch): https://qdrant.tech/documentation/embeddings/fastembed/
- Vector DB comparison (sqlite-vec vs Qdrant vs LanceDB, secondary, directional): https://zilliz.com/comparison/qdrant-vs-lancedb
- Embedding model comparison, Apple Silicon (secondary, unverified numbers): https://contracollective.com/blog/local-embeddings-apple-silicon-nomic-bge-qwen3-m5-max-2026
- Ollama embedding models 2026 (secondary): https://www.morphllm.com/ollama-embedding-models
- Reranker roundup (secondary): https://futureagi.com/blog/best-rerankers-for-rag-2026/
- Hybrid search in production, BM25 vs dense (practitioner): https://tianpan.co/blog/2026-04-12-hybrid-search-production-bm25-dense-embeddings
- Hybrid retrieval decision framework (practitioner): https://tianpan.co/blog/2026-04-17-hybrid-retrieval-architecture-beyond-embeddings
- Chunking strategies 2026 guide (secondary): https://blog.premai.io/rag-chunking-strategies-the-2026-benchmark-guide
- MDKeyChunker, Markdown-aware chunking preprint (small eval): https://arxiv.org/pdf/2603.23533
- Query rewriting, DMQR-RAG: https://pdf.arxiv.org/pdf/2411.13154
- Query rewriting ablation (rewriting helps via coverage, cost-aware routing): https://huggingface.co/papers/2609.05637
- Query rewriting practitioner write-up: https://tianpan.co/blog/2026-04-26-query-rewriting-rag-retrieval-shape
- Agentic search vs vector DB for coding agents (secondhand): https://www.besthub.dev/articles/why-claude-code-and-cursor-abandoned-vector-databases-for-agentic-retrieval-9dad68e8f191
- Agentic search for code, counterpoint: https://jacar.es/en/code-agents-without-vector-search/

## Caveats on sources

- The LanceDB landing page for hybrid search returned a 404 in one fetch; the docs above were reached through search results and should be re-checked.
- Several sources are secondary or vendor blogs. Numbers are directional, not controlled comparisons.
- Windows-specific installation behavior for every store and model listed above was not verified in sources. Test before committing.
