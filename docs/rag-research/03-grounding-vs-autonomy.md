# Grounding vs. Model Freedom: Investigation Design for the SRE Copilot

Research date: 2026-11-16. Scope: how the copilot should balance runbook/doc grounding against the frontier model's own reasoning, and how Claude Code can enforce that balance.

## 1. Summary recommendation

1. **Make the model's reasoning the engine and runbooks the evidence source.** Use a hypothesis-driven loop: generate 2-4 competing hypotheses from the incident, test each with read-only queries, and prune on evidence. Runbooks seed hypotheses and checks; they do not decide the answer.
2. **Retrieval should be a tool the agent calls, not a fixed pre-step.** Retrieve on demand for specific sub-questions. Always-retrieve on every turn adds noise and cost, and the evidence on agentic RAG is mixed, not a clear win in either direction.
3. **Every claim carries one of four labels**, each with a required source or an explicit "no source": `RUNBOOK`, `DOC`, `TELEMETRY` (observed via read-only tools), `INFERENCE` (model reasoning, unverified). Only `RUNBOOK`, `DOC`, and `TELEMETRY` can support a conclusion alone; `INFERENCE` must be marked for a human to verify.
4. **Use a separate read-only verifier pass** (a fresh subagent with a restricted toolset) to check the final causal claim against the raw evidence, not against the first agent's summary. Do not rely on the same model re-reading its own answer to self-correct.
5. **Confidence must be tied to evidence counts, not model tone.** Define the scale in CLAUDE.md, and require the report to list the evidence that would falsify the top hypothesis and whether that check was run.

## 2. Evidence base (what the sources do and do not support)

| Claim | Evidence | Strength |
|---|---|---|
| Hypothesis-driven, sub-hypothesis-pruning investigation works in production SRE tooling | Datadog's Bits Investigation design: generate root-cause hypotheses, split into sub-hypotheses, pursue supported branches, prune others. They report that summarizing all telemetry into one prompt scaled input tokens linearly and degraded results, and that targeted per-hypothesis queries fixed this. ([Datadog](https://www.datadoghq.com/blog/building-bits-ai-sre.md)) | Vendor blog. The "up to 95%" resolution claim is self-reported and its method is undisclosed. The architecture lesson is still useful. |
| An earlier, "superficially correct" answer was wrong; testing alternatives found the real cause | Same Datadog post: an earlier version stopped at OOM kills, while the newer version traced large payloads as the cause. ([Datadog](https://www.datadoghq.com/blog/building-bits-ai-sre.md)) | Anecdote, but it matches the anchoring failure mode directly. |
| Agentic retrieval is not uniformly better; unnecessary retrieval can hurt | arXiv 2601.07711 (Ferrazzi et al., Jan 2026, rev. Apr 2026) compares Enhanced vs. Agentic RAG. Search snippets report that Agentic RAG did better on intent handling in narrow domains, lost on a broad fact-verification dataset (FEVER) partly because it retrieved unnecessarily, and cost up to 3.6x more. The fetched abstract gave no numbers, so the cost and FEVER figures come from a search snippet and are unverified. ([arXiv abs](https://arxiv.org/abs/2601.07711)) | Preprint. Supports "retrieval as a decision," not "always retrieve" or "never retrieve." |
| Citations can look right without being relied on | Wallat et al. (ICTIR 2025, arXiv 2412.18004) separate correctness (the cited doc supports the claim) from faithfulness (the model actually relied on the doc). Their experiments found up to 57% of citations lacked faithfulness, using Command-R+; the figure comes from the abstract as surfaced in search. ([arXiv](https://arxiv.org/pdf/2412.18004)) | Peer-reviewed, but the 57% figure is model-specific. Directly relevant to fake-looking runbook citations. |
| Citation metrics disagree | arXiv 2408.12398 finds no single faithfulness metric is consistently best, and existing metrics struggle most with partial support. ([arXiv](https://arxiv.org/abs/2408.12398)) | Search-result abstract only. Supports multi-signal checks over one score. |
| Self-correction without external feedback can degrade reasoning | Huang et al. (ICLR 2024, arXiv 2310.01798): intrinsic self-correction reduced Llama-2 GSM8K accuracy from 62.0% to 36.5% over two rounds. Gains from earlier papers largely depended on oracle labels. Authors recommend external verification. ([arXiv](https://arxiv.org/abs/2310.01798v2)) | Peer-reviewed. Direct evidence against "the model re-reads its own answer and fixes it." Verification must use external evidence. |
| Agents should take ground truth from the environment at each step | Anthropic, "Building Effective Agents": agents should gather ground truth from tool results at each step, add checkpoints for human feedback, and start with the simplest workflow that works. ([Anthropic](https://www.anthropic.com/engineering/building-effective-agents)) | Primary vendor guidance. Supports read-only telemetry as the evidence anchor. |
| Multi-agent research systems cost much more; orchestration and task specs decide quality | Anthropic's multi-agent research system: agents use about 4x chat tokens, multi-agent about 15x. Vague delegation led to duplicated work and gaps. Explicit objectives, output formats, and boundaries fixed it. An LLM judge scored against a rubric with a 0.0-1.0 score and pass/fail. ([Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)) | Primary vendor post. Supports narrow, explicit subagent briefs and paying for a second opinion only on high-stakes conclusions. |
| Claude's citations feature returns exact passages and is efficient on output tokens | Anthropic Citations docs: citations return the passages that support each claim, and `cited_text` does not count toward output tokens. Enabling it adds some input tokens. ([Anthropic docs](https://platform.claude.com/docs/en/build-with-claude/citations)) | Primary docs. Use it for runbook RAG chunks so that citations point to real character or block spans instead of model-written quotes. It does not prove reliance, so keep the verifier pass. |

## 3. Ranked patterns with tradeoffs

### Pattern 1 (recommended): Hypothesis-driven investigation with evidence ledger

- **How it works:** At the start of the incident, the agent writes 2-4 hypotheses, each with the telemetry that would confirm it and the telemetry that would refute it. For each hypothesis it runs targeted read-only queries and records each result as support, refute, or inconclusive. Hypotheses are pruned or kept based on that ledger. Runbooks are consulted for the check steps of each hypothesis.
- **Why:** Datadog's production experience and the anchoring failure they describe point to this shape. It also suits the existing workflow: the checklist before approval is a list of hypotheses and checks.
- **Tradeoffs:** More tool calls and tokens. Needs an explicit stopping rule (for example, max N checks per hypothesis, or stop when one hypothesis has two independent confirmations and the others have a refuting result).
- **Failure mode it addresses:** Anchoring on the first runbook hit.

### Pattern 2 (recommended): Retrieval as a tool with explicit retrieval triggers

- **How it works:** The runbook RAG is an MCP tool. The agent calls it for: (a) the first check of a known alert type, (b) any step it is about to recommend a command for, (c) when a hypothesis needs a documented procedure. The agent logs each retrieval query and why.
- **Why:** The 2601.07711 results suggest unnecessary retrieval hurts on broad tasks, and agentic retrieval costs more. Retrieval-as-decision fits this copilot, where the question varies widely across incidents.
- **Tradeoffs:** The agent can skip a relevant runbook. Mitigation: the checklist step is mandatory, and the pre-approval checklist must list the runbooks consulted or "none found for alert X."
- **Failure mode it addresses:** Over-trust of RAG, and retrieval that is more confident than the situation supports.

### Pattern 3: Labeled claims with evidence types (see section 4)

- **How it works:** Every statement in the report is tagged by evidence type, and every tag has a pointer (runbook ID and span, doc URL, or telemetry query ID). Untagged claims are rejected by the report validator or flagged.
- **Why:** This is the simplest mechanism for making grounding visible to the human, and it gives the verifier a concrete list of things to check.
- **Tradeoffs:** Output verbosity. Mitigation: keep labels short.
- **Failure mode it addresses:** Hallucinated citations and mixing model inference with sourced fact.

### Pattern 4: Independent verifier subagent (second-opinion pass)

- **How it works:** After the main agent drafts the report, spawn a subagent with `tools: Read, Grep, Glob` (or the MCP telemetry tools only, no Write/Edit, and no Bash unless a `PreToolUse` hook restricts it). Give it the draft's causal claim, the raw evidence queries and their outputs, and the runbook spans cited. It asks: does the evidence support the claim, and what alternative explains the same evidence? It does not receive the main agent's reasoning, only the evidence and the claim.
- **Why:** A subagent starts with a fresh context and does not inherit the parent conversation, so it avoids the parent's anchoring (see sub-agents docs). Huang et al. show that self-review without external evidence is unreliable, so the verifier must look at evidence, not just re-read the draft.
- **Tradeoffs:** Extra cost and latency. Use it on the top hypothesis and high-severity incidents, not on every claim.
- **Caveat:** The verifier is the same model family. Its independence is in context and evidence, not in weights. Do not present it as an independent expert.

### Pattern 5: Explicit "model freedom" budget

- **How it works:** The agent may propose hypotheses and reasoning steps that do not come from any runbook, but each one is tagged `INFERENCE` and must have a planned check that could confirm or refute it. Unverified inferences can appear in the report but cannot be the sole basis for a remediation command.
- **Why:** Keeps the model's reasoning useful, especially for novel failures, while preventing unverified reasoning from driving actions.
- **Tradeoffs:** Requires discipline in the report template.

### Pattern 6 (use sparingly): Multi-agent parallel hypothesis exploration

- **How it works:** Spawn one subagent per hypothesis, each with a narrow brief (hypothesis, checks to run, output format). Parent merges the ledgers.
- **Why:** Parallelizes checks; Anthropic and NeuBird-style designs use this.
- **Tradeoffs:** Token cost is high (Anthropic reports about 15x chat for multi-agent). Subagents can duplicate work or fixate without a good brief. Use only for multi-service incidents.

## 4. Evidence-labeling scheme (proposed)

| Label | Meaning | Required pointer | Can alone justify a remediation command? |
|---|---|---|---|
| `RUNBOOK` | Stated in an internal runbook in the RAG index | runbook ID, section, and span/block (use the Citations feature) | Yes, if the runbook step matches the observed alert and the preconditions are checked |
| `DOC` | Stated in external vendor or upstream docs | URL and retrieval date | Yes, for documented behavior, not for an unverified version claim |
| `TELEMETRY` | Observed by a read-only tool in this incident | tool name, query, timestamp, and result excerpt | Supports diagnosis; a command still needs a runbook or doc link |
| `INFERENCE` | Model reasoning not directly verified | the planned check that would verify it, marked "not yet run" or "run, inconclusive" | No. Must be verified before a human acts on it |
| `CONFLICT` | Two sources disagree | both pointers | No. Present both and say which the verifier favored and why |

Rules:
- Claims without a label are rejected by the report validator.
- A `RUNBOOK` label requires the cited span to exist in the retrieved result. The copilot must not paraphrase a runbook and label it as a quote.
- A `TELEMETRY` label requires the query to appear in the evidence ledger.

## 5. Confidence calibration

Avoid a free-text confidence like "high." Instead, define it from the evidence ledger:

- **High:** The top hypothesis has at least two independent `TELEMETRY` confirmations, no unresolved refutations, and a matching `RUNBOOK` or `DOC`. The verifier pass agreed.
- **Medium:** One confirmation plus a matching runbook, or two confirmations with an unresolved alternative.
- **Low:** Confirmations are from one signal only, or the best hypothesis conflicts with a source. Report the top two hypotheses.
- **Unknown:** Evidence does not discriminate between hypotheses. Say which read-only check would discriminate them and stop.

Also report: the falsifying check for the top hypothesis, and whether it was run.

## 6. Handling disagreement

- **Runbook vs. telemetry:** Telemetry wins for "what is happening now." The runbook still wins for "what the documented remediation is." Report the conflict and do not suggest the runbook command until the mismatch is resolved.
- **Runbook vs. doc:** Prefer the internal runbook for local procedure, and flag if it cites a doc version that is out of date. Do not silently pick one.
- **Two runbooks disagree:** Show both and mark `CONFLICT`. Do not merge steps from different runbooks into one procedure.
- **Model inference vs. runbook:** Present the runbook. Mark the inference as an alternative with its check.

## 7. Avoiding anchoring on the first hit

- Require the hypothesis list before any retrieval beyond the alert-matched runbook.
- Require the agent to run at least one check that could refute the top hypothesis.
- Retrieve a second runbook using a different query built from the alternative hypothesis, not from the alert text.
- The checklist shown to the human must list the top 2 hypotheses, not only the first.

## 8. Draft CLAUDE.md rules

These are context, not enforcement (per the Claude Code memory docs, CLAUDE.md is treated as context and "not enforced configuration"; use `permissions.deny` or `PreToolUse` hooks for hard blocks). Keep the file under 200 lines and put rarely needed detail in path-scoped rules or skills.

```markdown
## Investigation and evidence rules

1. Read-only. Never run a state-changing command. Remediation is written as commands for the human to run, never executed.
2. Before any diagnosis, list 2-4 competing hypotheses with the telemetry that would confirm and refute each. Show this list in the checklist for approval.
3. Retrieve runbooks with the runbook tool when: (a) starting an alert type, (b) about to recommend any command, (c) a hypothesis needs a documented procedure. Log each query and why. Do not retrieve for every turn.
4. Every claim in the report carries one label: RUNBOOK, DOC, TELEMETRY, INFERENCE, or CONFLICT, with the pointer defined in section 4. Untagged claims are not allowed.
5. Do not paraphrase a runbook and label it as a quote. Quote only from retrieved, cited spans.
6. INFERENCE cannot be the sole basis for a remediation command. Name the check that would verify it.
7. Do not stop at the first matching runbook or the first plausible cause. Test at least one alternative hypothesis, and state the evidence that would falsify the top one.
8. Confidence is High/Medium/Low/Unknown using the rubric in section 5. Do not use adjectives.
9. Before the final report, call the verifier subagent with the draft causal claim and the raw evidence (not your reasoning). Include its verdict. If it disagrees, report both views.
10. If a runbook and telemetry disagree, report the conflict. Do not pick silently.
```

Skill / subagent brief template for the verifier (put in `.claude/agents/verifier.md`):

```markdown
---
name: incident-verifier
description: Independently checks a draft root-cause claim against raw read-only evidence. Use before any final incident report.
tools: Read, Grep, Glob, mcp__telemetry__*
disallowedTools: Write, Edit
permissionMode: plan
---
You receive a draft causal claim and a list of evidence records (query, timestamp, result excerpt, cited runbook spans). You do not receive the drafter's reasoning; do not ask for it.
Task:
1. State whether the evidence supports the claim. Cite evidence record IDs.
2. Give at least one alternative explanation that fits the same evidence, and the single check that would discriminate it. Run that check if the telemetry tools allow it.
3. Check each cited runbook span exists in the provided excerpts. Flag any that do not.
Output: VERDICT (supports / partly / does not support), ALTERNATIVES, MISSING CHECKS, CITATION CHECK. Under 300 words.
```

Note: the `tools` and `permissionMode` fields follow the sub-agents docs. Verify the MCP tool-name pattern against the local MCP server config before use. Bash is omitted on purpose; if it is needed, add a `PreToolUse` hook that allows only read-only commands.

## 9. Risks and failure modes

| Failure mode | Mechanism | Mitigation |
|---|---|---|
| Over-trust of RAG | Runbook hit treated as ground truth, even when the runbook describes a different version or cluster | Label `RUNBOOK` requires a version/context match check; verifier checks it |
| Hallucinated or loose citations | Model writes a plausible runbook quote | Use the Citations feature so spans come from the source; validator rejects quotes not found in retrieved text |
| Citations without reliance | Cited doc looks right but the model reasoned from elsewhere (Wallat et al.: up to 57% unfaithful in their setup) | Verifier re-derives from evidence; treat citation as a pointer, not proof |
| Confirmation bias | The agent searches for evidence for the top hypothesis only | Mandatory falsification check; verifier generates an alternative |
| Anchoring on first hit | First runbook or first alert frames everything | Hypothesis list before retrieval; second retrieval from the alternative hypothesis |
| Self-correction degradation | Re-reading its own draft lowers accuracy (Huang et al.) | Use external evidence for review, not a self-review prompt |
| Over-retrieval cost and noise | Retrieving every turn adds tokens and distractors (2601.07711 FEVER result) | Retrieval triggers in CLAUDE.md; log retrieval reasons |
| Context degradation | All telemetry summarized in one prompt degrades results (Datadog) | Per-hypothesis targeted queries; subagent output is a condensed ledger |
| Compounding cost | Multi-agent runs use several times the chat tokens (Anthropic: ~15x) | Verifier only on high-severity or top-hypothesis conclusions; parallel hypothesis subagents only for multi-service incidents |
| Vendor-claim overfitting | Designs copied from marketing numbers (Datadog 95%) | Build your own eval set from past incidents with human-labeled root causes, and measure with a rubric |
| Instruction drift | CLAUDE.md treated as enforcement | Hard rules (read-only, no state change) enforced via `permissions.deny` and `PreToolUse` hooks, not CLAUDE.md text |

## 10. Evaluation plan (recommended, not yet run)

- Build 20-30 past incidents with human-confirmed root causes (the Anthropic post suggests starting around 20 real queries).
- Score each run on: correct root cause in top 2, label accuracy (are the RUNBOOK/DOC labels valid spans?), unsupported-claim count, and verifier agreement.
- Compare three configurations: runbook-always-first, retrieval-as-tool, and retrieval-as-tool plus verifier. Measure accuracy and tokens. This tests the open question in section 2 for this workload instead of relying on the general literature.

## 11. Sources

- Datadog, Bits AI SRE architecture: https://www.datadoghq.com/blog/building-bits-ai-sre.md
- Anthropic, Building Effective Agents: https://www.anthropic.com/engineering/building-effective-agents
- Anthropic, How we built our multi-agent research system: https://www.anthropic.com/engineering/multi-agent-research-system
- Claude Code, Subagents: https://code.claude.com/docs/en/sub-agents
- Claude Code, How Claude remembers your project (CLAUDE.md): https://code.claude.com/docs/en/memory
- Anthropic API docs, Citations: https://platform.claude.com/docs/en/build-with-claude/citations
- Ferrazzi et al., Is Agentic RAG worth it? arXiv 2601.07711: https://arxiv.org/abs/2601.07711
- Wallat et al., Correctness is not Faithfulness in RAG Attributions, arXiv 2412.18004: https://arxiv.org/pdf/2412.18004
- Comparative analysis of faithfulness metrics and humans in citation evaluation, arXiv 2408.12398: https://arxiv.org/abs/2408.12398
- Huang et al., Large Language Models Cannot Self-Correct Reasoning Yet, arXiv 2310.01798 (ICLR 2024): https://arxiv.org/abs/2310.01798v2
- Agentic retrieval and control-loop survey (SoK), arXiv 2603.07379: https://arxiv.org/pdf/2603.07379

## 12. Open items and limits

- The 2601.07711 cost (up to 3.6x) and FEVER figures come from a search snippet; the fetched abstract had no numbers. Verify against the full paper before quoting.
- The Wallat et al. 57% figure is from the abstract as surfaced in search and is specific to Command-R+.
- Datadog's accuracy and "95%" figures are self-reported and undisclosed in method.
- No source I found directly tests "independent subagent verifier" vs. "single agent" on incident root-cause accuracy. That is an open question, and section 10 is the way to answer it locally.
- The Anthropic subagent docs were fetched with a truncated tail (about 16.6K characters unread). The fields used in section 8 come from the first 100K characters.
