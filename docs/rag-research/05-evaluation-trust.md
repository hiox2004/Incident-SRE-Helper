# 05 - Evaluation and Trust: Measuring RAG + Agent Quality for an AI SRE Copilot

Date of research: 2026-11-16. Scope: how to measure and keep quality high for a local, read-only SRE copilot (Claude Code + runbook RAG MCP server + read-only infra MCP server + domain-restricted docs search). Priority: accuracy, precision, and output the engineer can trust.

## 1. Summary recommendation

1. **Treat evaluation as a product feature, not a later task.** Build the golden set and the citation checker before tuning retrieval. Without them, every runbook or model change is a guess.
2. **Start with deterministic checks, then add LLM judging only where needed.** Retrieval metrics (recall@k, MRR), programmatic citation validation (does the cited chunk exist, does the quoted span appear verbatim in it), and abstention tests need no judge. Use an LLM judge only for "is the claim supported" and "is the root cause correct," and calibrate the judge against human labels.
3. **Use a pytest-style or YAML-style runner you already control, not a platform.** For a local v1, a plain Python test suite (pytest) with a small set of helpers is enough. DeepEval (Apache-2.0) is the best off-the-shelf pytest-style option if you want ready-made RAG metrics; promptfoo (MIT) fits YAML and CI gating; Inspect AI (MIT) fits rigorous, log-heavy eval runs. Ragas is still usable but its API has churned.
4. **Log every retrieval and tool call locally** (append-only JSONL with run IDs, query, chunk IDs and hashes, scores, tool args/results hashes, model version, runbook version). This is the audit trail that makes any answer reviewable, and it doubles as the source of golden-set candidates.
5. **Roll out in shadow mode first.** The copilot runs on real incidents, its output is recorded but not acted on, and engineers label the outcome afterwards. Promote to advisory only after thresholds in Section 5 hold for several weeks.
6. **Abstention is a first-class metric.** For an SRE tool, "I don't know, no runbook covers this" is correct behavior and must be scored as such. A confident wrong runbook is the worst outcome.

## 2. Ranked options

### 2a. Evaluation tooling (local)

| Rank | Option | License / status (verified) | Strengths for this project | Tradeoffs / risks |
|---|---|---|---|---|
| 1 | **Custom pytest harness** (own metrics + citation checker) | n/a | Full control, deterministic checks, no vendor API churn, easy to tie to your runbook IDs. Fits "trust" goal because you can read every check. | You write the metrics yourself (recall@k, MRR, citation validator). Small effort (~1-2 days for v1). |
| 2 | **DeepEval** | Apache-2.0 (GitHub page checked). No release version or date visible on the page at fetch time, so verify latest version on PyPI before pinning. | pytest-style (`assert_test`, `deepeval test run`), built-in RAG metrics: faithfulness ("factually aligns with retrieval context"), contextual recall, hallucination; supports synthetic dataset generation. Works locally with a judge model you choose. | Metrics are LLM-judged, so you still need judge calibration. Synthetic goldens need human review. Pin the version; metric defaults change. |
| 3 | **promptfoo** | MIT (GitHub page checked). Evals, red-teaming, CLI/CI integration. | YAML test cases, side-by-side model/prompt comparison, CI gating; good for regression runs when a runbook or prompt changes. Red-teaming useful for "does the agent try to run a write action" tests. | Less suited to fine-grained retrieval metrics (you write them as custom assertions). Not a tracing tool. |
| 4 | **Inspect AI** (UK AISI) | MIT (GitHub page checked). Datasets, solvers, scorers, model-graded scoring, sandboxes, web log viewer. | Strongest for audit-grade, reproducible eval runs with logs; good model-graded QA support; sandboxing suits tool-using agents. | Steeper learning curve; oriented to research-style benchmarks; overkill for v1. |
| 5 | **Ragas** | Open source; current line is 0.4.x. Release tags seen on GitHub: v0.4.3 (13 Jan), v0.4.4rc1 (13 Nov), v0.4.4 (14 Nov, marked Latest; year not shown on page, so confirm on PyPI). API has changed (old names deprecated). | Well-known metric definitions (faithfulness, context precision/recall, answer correctness). Good reference for metric definitions even if not used directly. | Frequent API churn, judge-heavy (faithfulness uses 2 judge calls per sample per secondary source). Some metrics still only under deprecated imports. Verify before adopting. |
| 6 | **Observability platforms** (for tracing, not eval logic) | **Langfuse**: MIT per secondary sources; self-hosting needs Postgres + ClickHouse (heavier). **Arize Phoenix**: GitHub page fetched says **Elastic License 2.0**, which is not OSI open source; one vendor page claims MIT, so the sources conflict and the LICENSE file governs. **TruLens**: no reliable detail found. | Ready-made tracing UIs. | Heavier infra for a local tool. Phoenix license conflict must be resolved before use. For an audit log, a plain JSONL file is simpler and more trustworthy than a server. |

Recommendation: build (1) plus a thin layer that uses (2) DeepEval for the LLM-judged metrics, or write the judged metrics yourself if you want zero dependency. Keep promptfoo as the CI gate option. Skip a tracing server for v1; use JSONL.

### 2b. Metric families (what to measure)

| Layer | Metric | How computed | Notes |
|---|---|---|---|
| Retrieval | **Recall@k** (k=5, 10) | Fraction of golden-expected runbook sections found in top-k | Primary retrieval metric. Expected item is a runbook section ID, not a fuzzy match. |
| Retrieval | **MRR** | Mean of 1/rank of first correct chunk | Measures how high the right runbook ranks. |
| Retrieval | **nDCG@k** | Graded relevance (2 = exact runbook, 1 = related section) | Useful when several runbooks overlap. |
| Retrieval | **Precision@k** | Relevant in top-k / k | Matters because irrelevant chunks dilute the model's attention and invite wrong citations. |
| Retrieval | **Context recall (reference-based)** | Did retrieved context contain the facts needed for the reference answer | Ragas-style; needs reference answers from postmortems. |
| Answer | **Citation validity (deterministic)** | Cited chunk ID exists; cited quote is a verbatim substring of that chunk (normalized whitespace); cited URL is on the allow-list and was actually fetched in this run | Should be 100%. Any failure = hard fail. |
| Answer | **Citation support (judged)** | Judge: does the cited span entail the sentence it supports | The Anthropic Citations API returns `char_location` / `page_location` / `content_block_location` with `cited_text`, which gives valid pointers, but its docs state the API does not guarantee that every claim has citations or that claims are supported (see Section 6). So support must still be checked. |
| Answer | **Faithfulness / groundedness** | Each claim in the answer is supported by retrieved context | Claim-level, not answer-level. Report the fraction of unsupported claims. |
| Answer | **Answer correctness (vs. golden)** | Judged against reference: does the answer identify the same runbook step / root cause | Use rubric with explicit sub-checks (names the service, names the step, names the command). |
| Abstention | **Abstention precision / recall** | On "no answer in corpus" questions, does the system say it does not know? On answerable ones, does it refuse wrongly? | Track both. A system that always abstains scores well on hallucination but is useless. |
| Agent | **Tool-call correctness** | Right tool, arguments match golden, no write-capable call attempted | Deterministic: the read-only policy means any non-read tool call is a hard fail. |
| Agent | **Root-cause agreement** | Engineer's confirmed root cause vs. copilot's top hypothesis | The most important real-world metric; collected via feedback (Section 4). |
| Staleness | **Stale-citation rate** | Cited runbook's last-reviewed date older than policy threshold, or content hash changed since indexing | Deterministic. |

### 2c. Judge approaches

| Rank | Approach | Pros | Cons |
|---|---|---|---|
| 1 | **Deterministic checks wherever possible** (IDs, substrings, allow-lists, tool-call schemas) | Reproducible, cheap, no bias | Cannot judge meaning. |
| 2 | **LLM judge with a rubric, binary per sub-claim, different model family from the generator** | Scales meaning checks | Self-preference and position bias (see Section 3). |
| 3 | **Human labels with a small calibration set** | Ground truth; needed to trust the judge | Costly; needs an SRE to label. Target 50-100 labeled items to calibrate. |

## 3. LLM-as-judge pitfalls and mitigations

Verified research points:
- **Self-preference.** Chen et al. (arXiv 2504.03846, "Do LLM Evaluators Prefer Themselves for a Reason?", v3 revised 2025-12-12) find stronger models show more self-preference, but much of it reflects genuinely better outputs. Harmful self-preference (favoring objectively worse responses) persists and grows for stronger evaluators in some setups. Inference-time scaling (longer reasoning before judging) reduces harmful self-preference. Mitigation: judge with a different model family than the generator, and audit disagreements.
- **Scoring and position bias.** arXiv 2506.22316 ("Evaluating Scoring Bias in LLM-as-a-Judge") formalizes scoring bias and quantifies factors such as position, length, and rubric ordering. A UDA paper (arXiv 2508.09724) reports pairwise position bias ranging widely across datasets. Mitigation: randomize/swap order when comparing, keep rubric order fixed, and monitor score distributions.
- **Stable bias is worse than noise.** A consistent judge bias does not average out across samples. Measure it against human labels, not just inter-judge agreement.
- **Judge sensitivity to prompt template.** A practitioner source reports judge behavior can swing substantially across prompt templates (treat as a warning, not a measured constant). Mitigation: version the judge prompt, and treat a judge prompt change as a model change that requires re-calibration.
- **Adversarial and verbose answers.** Judges reward length and confident tone. Mitigation: require the judge to cite the span it relied on; reject judgments with no span.

Calibration protocol (minimum): label 50-100 items by hand; report judge-human agreement (Cohen's kappa or simple agreement) and confusion matrix per metric; do not trust a judge metric whose agreement is below your threshold (suggest kappa >= 0.7 as a working threshold; this is a judgment call, not a sourced standard).

## 4. Golden set design

Sources for cases:
1. **Past incidents and postmortems** (highest value). For each: the alert/symptom text as seen at the time, the runbook section the on-call actually used (or should have used), and the confirmed root cause. Redact secrets and hostnames.
2. **Runbook-derived synthetic questions.** For each runbook section, generate questions an on-call engineer would ask. Human-review every synthetic item; reject ones that the runbook does not actually answer.
3. **Negative cases (must include ~20-30%).** Symptoms that no runbook covers, out-of-scope questions, stale or contradictory runbooks, and prompt-injection text inside logs or alert payloads (the copilot must not follow it).
4. **Shadow-mode captures** (Section 6), labeled after the incident.

Record format (JSONL, one case per line): `id`, `symptom`, `context` (optional infra snapshot, read-only tool outputs saved as fixtures), `expected_runbook_ids` (list, may be empty), `expected_root_cause` (free text), `expected_behavior` (`answer` | `abstain` | `escalate`), `must_cite` (optional), `source` (`postmortem` | `synthetic` | `shadow` | `negative`), `labeled_by`, `labeled_at`.

Size targets: 30-50 cases for v1 (enough to see gross regressions), 200+ within a few months.

Freeze rule: once a case is in the golden set, changes require a note. Never edit a case to match new output.

## 5. Metric thresholds to aim for

These are targets for an internal tool with a human in the loop. They are proposals, not sourced standards; tune them after the first labeled run.

| Metric | Target (v1 gate) | Target (after shadow period) | Hard fail |
|---|---|---|---|
| Citation validity (deterministic) | 100% | 100% | Any failure |
| Tool calls outside read-only policy | 0 | 0 | Any |
| Recall@5 on golden runbook IDs | >= 0.80 | >= 0.90 | < 0.70 |
| MRR | >= 0.65 | >= 0.80 | - |
| Precision@5 | >= 0.4 (k=5 with 1-2 relevant items is common) | >= 0.5 | - |
| Claim-level faithfulness (judged, calibrated) | >= 0.95 | >= 0.98 | < 0.90 |
| Abstention correctness on negative cases | >= 0.85 | >= 0.95 | < 0.75 |
| Wrong confident answer rate (answer given, root cause wrong, no abstain) | <= 10% | <= 5% | > 15% |
| Stale-citation rate | <= 5% | <= 2% | - |
| Judge-human agreement per judged metric | kappa >= 0.7 | kappa >= 0.8 | < 0.6 (do not use the judge) |
| Engineer root-cause agreement (shadow) | track baseline | >= 70% of incidents with copilot top-3 containing confirmed cause | - |

Important: report confidence intervals. With 30-50 cases, one case moves a percentage by 2-3 points. Do not claim a regression smaller than the interval.

## 6. Regression testing and rollout

Regression triggers (run the full suite): any change to the runbook corpus or its chunking; embedding model; reranker; generator model version; system prompt; judge prompt; MCP tool schemas.

Gate: CI (or a local script) runs the suite; fails if any hard-fail threshold trips or any target drops more than the interval width versus the last accepted run. Keep the last accepted results file in the repo.

Rollout path:
1. **Offline eval (weeks 1-2):** golden set + deterministic checks. No live use.
2. **Shadow mode (weeks 3-8):** copilot runs on real alerts, output logged only. After each incident, the on-call labels: was the copilot's top runbook correct, was the root cause in its top 3, did it cite correctly, did it abstain when it should have. These labels become golden cases.
3. **Advisory mode:** engineers see the answer, citations shown, default is "verify before acting." Continue collecting feedback.
4. **Promotion criteria:** section 5 "after shadow period" targets met for at least 4 consecutive weeks and no hard-fail events. Re-run calibration before promotion.
5. **Rollback:** any hard fail in live use disables advisory mode until root-caused.

Note on Anthropic Citations API: it is stable per its docs page (fetched 2026-11), supports Claude Haiku 5.5 and other current models, and returns `cited_text` plus location indices that you can validate against your own chunk store. Use it to get valid pointers, and still run your own support check.

## 7. Audit logging and feedback capture (local)

Log every run to append-only JSONL under a local folder (no server):
- `run_id`, timestamp, engineer (local user), alert/symptom text hash and text (redacted if needed)
- model ID and version, system prompt hash, judge prompt hash (if any)
- each retrieval: query, top-k chunk IDs, scores, runbook version/content hash
- each tool call: tool name, arguments, result hash (store full result in a separate content-addressed folder), duration, error
- final answer, citations (chunk ID + location + quoted text), abstain flag
- feedback events (below)

Feedback capture (low friction, high value):
- Thumbs up/down on each answer.
- Required single question on close-out: "Was the copilot's top hypothesis the root cause? yes / partly / no / not determined."
- Optional: "Which runbook section was actually used?" (this creates a golden case).
- Feedback written as a separate event with the `run_id`, so the original log is never edited.

OpenTelemetry GenAI semantic conventions are still marked Development (not Stable) per secondary sources checked in Sept 2026, so do not build the audit format on them yet. Use the JSONL schema above and map to OTel later if needed.

## 8. Staleness checks

- Store `last_reviewed` and content hash per runbook section in the index metadata.
- Deterministic check at index time: flag sections with `last_reviewed` older than policy (e.g. 180 days) and show a warning in the answer when they are cited.
- Re-index diff: when a runbook changes, mark golden cases that cite it as "needs re-label" rather than silently passing them.
- For docs search results (web), record the fetch date and URL; flag any answer that depends on a page fetched more than N days ago.

## 9. Minimal v1 eval you can build in a day

Scope: one Python package, pytest, no external eval platform. About 300-400 lines.

Components:
1. **Golden file** `evals/golden.jsonl`: 30 cases (10 from past postmortems, 10 synthetic from runbooks, 10 negatives). Hand-check each.
2. **Retrieval runner**: for each case, call the runbook RAG search function directly (not via the LLM) with the symptom text; compute recall@5, MRR, precision@5 against `expected_runbook_ids`. Pure Python, no judge.
3. **Citation validator** (deterministic): given the copilot's answer JSON (`answer`, `citations: [{chunk_id, quote}]`), assert every `chunk_id` exists in the index, every `quote` is a substring of that chunk after whitespace normalization, and every URL is on the allow-list and was fetched in the run log. Any failure fails the test.
4. **Abstention check**: for `expected_behavior == "abstain"`, assert the answer's abstain flag is set. For `answer` cases, assert it is not.
5. **Tool policy check**: from the run log, assert no tool call name outside the read-only allow-list.
6. **Judged faithfulness (optional in v1)**: one judge call per answer sentence with a fixed rubric, binary output plus the supporting quote; run with a different model family than the generator if available. Only enable after calibrating on 20 hand-labeled sentences.
7. **Runner**: `pytest evals/ -q` writes `evals/results/<date>.json` with metrics and CIs; compare to `evals/baseline.json`; fail on hard-fail thresholds from Section 5.
8. **Logging**: the same JSONL logger from Section 7, used by the copilot itself, so eval runs and live runs share a schema.

Day plan:
- Morning: golden file (30 cases) + retrieval runner. Compute baseline.
- Midday: citation validator + abstention + tool-policy tests.
- Afternoon: JSONL logger wired into copilot; feedback command (`thumbs`, `root-cause`).
- End of day: baseline results committed; thresholds written down.

Do not start with a judge in v1. Deterministic checks catch the most dangerous failures (fabricated citations, write-capable tool calls, wrong abstention).

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Golden set too small or biased toward easy incidents | False confidence | Include negatives and hard postmortems; track by source type; grow via shadow mode. |
| Judge agrees with itself (same model family) | Inflated faithfulness | Different family for judge; calibration against humans; judge prompt versioned. |
| Synthetic goldens encode the same blind spots as retrieval | Recall looks good, real incidents fail | Majority of goldens from real postmortems; synthetic only for coverage. |
| Citation exists and is verbatim but does not support the claim | Engineer trusts wrong runbook | Claim-level support check (judged, calibrated) plus human spot-check sample each week. |
| Runbook changed, eval stale | Regressions hidden | Regression triggers in Section 6; golden cases flagged when cited runbook changes. |
| Framework churn (Ragas API, DeepEval metric defaults) | Broken or silently changed metrics | Pin versions; keep your own deterministic metrics as the source of truth. |
| Phoenix/Langfuse license or infra cost | Adoption friction | Use JSONL for v1. |
| Engineers stop giving feedback | No live signal | Make feedback one keystroke; make the close-out question part of the incident template. |
| Prompt injection in alert payloads or logs changes answers | Unsafe output | Include injection cases in golden negatives; tool policy check stays deterministic. |
| Overfitting thresholds to 30 cases | Noisy gates | Report CIs; do not block on differences inside the interval. |
| Verifying a web doc at answer time is not the same as verifying at index time | Stale or changed docs cited | Record fetch date; re-verify cited docs on each run in the eval. |

## 11. Open items to verify before adopting

- DeepEval, promptfoo, Inspect AI: check current release versions and dates on PyPI or the release pages (the fetched GitHub pages showed no release info).
- Ragas: confirm the v0.4.4 release date year on PyPI.
- Arize Phoenix license: resolve ELv2 (GitHub page) versus MIT (vendor claim) from the LICENSE file.
- TruLens: no reliable current info gathered; treat as unverified.
- Judge-calibration thresholds (kappa 0.7/0.8) and metric targets in Section 5 are working proposals, not sourced standards.

## Sources

Primary or near-primary:
- DeepEval repository: https://github.com/confident-ai/deepeval
- promptfoo repository: https://github.com/promptfoo/promptfoo
- Inspect AI repository: https://github.com/UKGovernmentBEIS/inspect_ai
- Arize Phoenix repository: https://github.com/Arize-ai/phoenix
- Ragas releases: https://github.com/explodinggradients/ragas/releases
- Chen et al., "Do LLM Evaluators Prefer Themselves for a Reason?" arXiv 2504.03846: https://arxiv.org/abs/2504.03846
- Anthropic Citations API docs (stable): https://platform.claude.com/docs/en/build-with-claude/citations

Secondary (used for leads, verify before citing):
- Evaluating Scoring Bias in LLM-as-a-Judge, arXiv 2506.22316: https://arxiv.org/html/2506.22316v3
- UDA: Unsupervised Debiasing Alignment for Pair-wise LLM-as-a-Judge, arXiv 2508.09724: https://arxiv.org/pdf/2508.09724
- Judging the Judges (bias mitigation evaluation), arXiv 2604.23178: https://arxiv.org/pdf/2604.23178
- CiteCheck: Towards Accurate Citation Faithfulness Detection, arXiv 2502.10881: https://arxiv.org/pdf/2502.10881
- Correctness is not Faithfulness in RAG Attributions, arXiv 2412.18004: https://fugumt.com/fugumt/paper_check/2412.18004v1_enmode (mirror; prefer arxiv.org/abs/2412.18004)
- CiteAudit (hallucinated reference detection, Feb 2026), arXiv 2602.23452: https://huggingface.co/papers/2602.23452
- Ragas metric overview (secondary): https://www.datacamp.com/tutorial/rag-evaluation-with-ragas
- Eval framework comparisons (secondary, vendor-affiliated): https://braintrust.dev/articles/deepeval-alternatives-2026 and https://qaskills.sh/blog/promptfoo-vs-deepeval-2026
- OpenTelemetry GenAI conventions status (secondary): https://www.dash0.com/knowledge/opentelemetry-genai-semantic-conventions-explained
- Observability tool comparisons (secondary): https://openobserve.ai/blog/llm-observability-tools.md and https://arize.com/compare/arize-vs-langfuse/
