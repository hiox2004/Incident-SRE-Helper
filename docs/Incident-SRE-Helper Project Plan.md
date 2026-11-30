# Incident-SRE-Helper: Project Plan

Nov 30, 2026 · @Meher

## What we are building

A terminal copilot for on-call engineers. You give it a Jira ticket. It reads your runbooks, dashboards and past incidents, narrows down the likely cause with evidence, and suggests safe next steps. It never changes anything on your systems: humans act, the copilot advises.

It is built for a real SRE who asked for it, so we work with them from week one. Learning LangGraph comes first and there is no ship date, but the bar is that it saves a real on-call engineer time.

The AI behind it is GitHub Copilot in the terminal. While we build, Claude Code stands in for it. Both sit behind one small piece of code called the provider adapter, so swapping them touches one file.

The copilot only learns from an incident after a human confirms the cause. That keeps wrong guesses out of the knowledge base.

## Words you will see

| Term | What it means here |
| --- | --- |
| Incident | Something broke or slowed down in production and someone must investigate. |
| Root cause | The real reason it broke, not the first symptom someone noticed. |
| Runbook | A how-to in Confluence: "if X happens, check Y, then do Z". |
| LLM | The AI model that reads text and decides what to do next. |
| Agent | An LLM given one job and a few tools, able to take several steps on its own. |
| Tool | A function an agent can call, such as "search Jira" or "show Kafka consumer lag". |
| LangGraph | The Python library that wires agents together as a flowchart that can loop, pause and resume. |
| State | The shared notebook for one incident: symptoms, findings, graphs, hypotheses. |
| Node and edge | A node is one step, usually an agent. An edge is the arrow saying what runs next. |
| Liaison | The only AI role that talks to the engineer: asks a couple of questions, gives short updates and collects approvals. |
| Hypothesis | A guess about the cause, with evidence for and against. We test several at once. |
| RAG | Look up relevant documents first (runbooks, past incidents), then let the LLM answer using them. |
| MCP | A standard plug for connecting tools to an LLM app. Grafana and Atlassian publish ready-made ones. |
| Human-in-the-loop | A pause where the workflow waits for a person to approve or correct. |
| Read-only | Credentials that can look but never change anything. Our safety foundation. |
| Provider adapter | One small piece of code every AI call goes through, so we can swap Claude Code for Copilot by changing one file. |
| Typed tool | A tool with a fixed list of allowed arguments. The model cannot type free-form commands. |
| Fixture | A saved copy of a ticket or tool output, so we can test without touching live systems. |
| Eval | A repeatable test of the copilot's answers against incidents where we know the real cause. |

## How one incident flows

Every incident follows the same nine steps, from the first alert to a saved lesson.

&#91;embedded content: incident flow · 9 steps, 1 loop\]

Steps 5 and 6 repeat until the critic accepts the evidence, with a round counter as the hard cap, and nothing is saved until a human confirms in step 8. Phase 1 skips the loop and the live tools: it runs fixture versions of steps 1, 3 and 7, then step 8.

## The team of agents

Only five roles need an AI model. Everything else is ordinary code, which is cheaper, faster and easier to test.

| Role | Kind | Job | Phase |
| --- | --- | --- | --- |
| Liaison | AI | The only part that talks to the human. Accepts a ticket ID, pasted alert or plain-language description and turns it into one incident record. Asks at most 2 intake questions, shows a "what I know now" line within about 60 seconds, batches approval requests | 1 |
| Triage | Plain code | Numeric checks first: what changed recently, shared dependencies before the symptom service, severity and impact | 1 |
| Reporter | AI | Writes the report. Every claim cites a tool-output ID, otherwise it says "insufficient evidence" | 1 |
| Planner | AI | Proposes hypotheses and the next checks to run | 2 |
| Investigator | AI | One node, driven by an area pack per technology (see "Scaling: specialists and debugging areas"). New packs are added as folders, not code | 2 |
| Critic | AI | Tries to disprove the leading hypothesis and rejects claims without evidence | 2 |
| Mitigation menu | AI plus rules | Ranked options such as rollback, traffic shift, flag flip, scale or restart. Each is marked as a human action | 2 |
| Runbook, metrics, logs, changes, web fetch | Plain code (tools) | Fetch and normalize data. No AI inside | 2 to 3 |
| KB curator | Plain code plus human | Drafts the knowledge-base entry; the engineer confirms it | 3 |

In a live incident, stopping the damage often matters more than finding the root cause. So the copilot also keeps a ranked mitigation menu: rollback, traffic shift, feature-flag flip, scale or restart. Each item says what it would do, what it risks, and which evidence supports it. All of them are human actions. The copilot also flags when to escalate, and builds one time-aligned timeline of deploys, config changes and alerts, with every time shown in UTC.

Mitigation comes early. The mitigation menu is shown at the first checklist, with each item labelled as a human action and tied to its evidence. Refutation checks and the second opinion still run before the full report, but they do not hold back the mitigation options.

## Scaling: specialists and debugging areas

Adding a specialist or a debugging area is a config change, not a graph change.

- **Area pack.** Each specialist is a folder such as `areas/kafka/`. It holds a YAML file with: the signals it watches, the typed tools it may call (by name from the central catalog), the runbook tags it searches, known failure modes, a refutation check for each hypothesis, and a named owner.
- **Registry.** At startup every area pack is loaded and validated with Pydantic. A malformed pack stops the load; it does not run half-configured.
- **Routing.** The Planner picks areas from service-map tags. If no area matches, the generic path runs and the report says so.
- **Tools by name only.** Packs reference tools in one central catalog. They cannot add commands or arguments, so every area inherits the typed, read-only rules.
- **Fixed roles.** Triage, Critic and Reporter stay single. Only the Investigator is instantiated per area, so a new area adds no new role.
- **Evals per area.** CI rejects a pack without fixtures and at least three eval cases. An area is enabled only after it beats the generic baseline.
- **Caps across areas.** Round, tool-call and model-call caps apply to the whole incident, so more specialists cannot exceed the budget.

Adding an area means: write the folder, add its fixtures, get the owner's review of its tool list, and pass the eval gate.

Phase gating: Phase 2 adds areas one at a time. Each one must meet its eval gate before it is enabled.

## Tools for each system

Tools are typed: each one does one named job with a fixed, closed set of arguments. The model cannot type a free-form shell command. Name-based allowlists are not safe, because commands such as a Postgres COPY ... TO PROGRAM or nodetool snapshot pass a name check yet change things.

| Tool | What it can do | Guard |
| --- | --- | --- |
| Jira | Read the ticket, comments and linked tickets | Read-only token |
| Confluence | Search and read runbooks, chunked by heading path | Read-only token; sync is GET-only; no write path exists in v1 |
| Grafana | List dashboards, query a panel for the incident window | Read-only; dashboard catalog kept in the repo |
| Postgres | A fixed set of diagnostic queries (locks, slow queries, replication lag) | Read-only database role, enforced by the database itself |
| Kubernetes | get, describe, logs and events for named resources | No exec, no port-forward, a separate read-only identity held only by the infra server, in a dedicated kubeconfig, checked at startup with kubectl auth can-i |
| Cassandra, Kafka, Elasticsearch | Typed status calls (ring status, consumer lag, cluster health) | Read-only credentials; no snapshot or write calls exist |
| Web fetch | Fetch a page from an allowed domain | Our own tool with a domain allowlist and a log entry. The CLI's built-in web tools are to be switched off; not yet verified for Copilot (Phase 1 spike) |
| Knowledge base | Search past incidents | Writes only after human confirmation |

Every tool has a timeout of about 10 seconds and a circuit breaker. If a source is down we show partial findings and say which source failed. Output is size-capped and marked "showing N of M lines". Anything that needs a command outside these tools is shown to the engineer to run themselves.

## Graphs: real charts, no renderer

We draw our own charts from Grafana's data, because Grafana's image renderer is a heavy extra service you do not plan to run.

1. The Metrics agent finds the right dashboard and panel, using a small catalog that maps each service and component to its dashboards.
2. It reads that panel's query and runs it for the incident time window.
3. It computes numbers: normal level versus incident level, peak, 95th percentile and the moment the change started.
4. It plots the data with matplotlib and marks the alert time and any deploys with vertical lines, then saves a PNG.
5. The PNG goes into the report. The AI also receives the numbers, because models read trends from pictures well but exact values poorly.

If you later want the exact Grafana look, a headless-browser screenshot (Playwright) is the fallback.

## Knowledge base: how it learns

The system only learns from incidents a human has confirmed, because a wrong guess saved as knowledge would mislead every later investigation.

After the report, the workflow pauses and shows the engineer the proposed root cause and fix. They approve, edit or reject it, and only approved cases are saved.

A saved record holds:

- The symptoms and the exact error messages seen
- The confirmed root cause and the fix that worked
- Evidence links and the graphs
- The components involved and how long detection and resolution took
- Causes that were checked and ruled out, which saves time next time

To find records later, we search two ways at once: by exact words (error strings must match exactly) and by meaning (similar symptoms described differently). Both live in one local SQLite file. The agent searches after it has concrete evidence, not at the very start.

When a runbook was missing or wrong, the KB curator drafts a suggested edit as a local file for a human to approve and post to Confluence, so Confluence improves too.

**Fuller record.** Each case also stores a source reference, timestamps in UTC, the cluster, which versions it applies to, when it was last verified, whether a newer case supersedes it, who confirmed it, the runbook and version it relates to, and normalized error signatures. Search combines keywords (for exact error strings) with embeddings (for similar symptoms).

**Cold start.** An empty knowledge base helps nobody. We import 12 to 24 months of resolved Jira incidents and mark them "imported, unverified".

**Stronger confirm gate.** The engineer picks the evidence that proved the cause, and can mark a case "partially confirmed". Matches are shown as hypotheses to check, never as answers.

## Safety rules

Safety comes from limits written in code, not from asking the model nicely.

- Read-only everywhere: read-only database roles, tokens and service accounts. Humans run every fix.
- Typed tools only. Commands are argument lists, never shell strings.
- Hard caps in code: a round counter in the graph state is the real limit (LangGraph's recursion limit is only a backstop), plus caps on tool calls, output size, time and model calls per incident.
- Redaction before anything reaches the model, tested with a canary string that must never appear in a prompt. Secret scanning blocks writes and fails closed.
- Web pages, tickets and logs are untrusted text. They can never trigger a tool.
- Approvals are batched, sit in their own graph node, and are never cached. An engineer can grant a time-limited "read-only for this cluster" permission to avoid click fatigue.
- The audit log is append-only and hash-chained. Caches are short-lived, encrypted and purged at session end.
- CLI, MCP server and dependency versions are pinned.

## Where your data goes

Yes, data leaves your network. With Copilot as the model, every prompt goes to GitHub's servers, and that includes any ticket text, log lines and metric values we put in it. GitHub says it does not train on Business or Enterprise data, but [CLI prompts and outputs are typically kept for 28 days](https://github.com/orgs/community/discussions/183099), unlike IDE use, and [content exclusion rules are reported not to cover the CLI](https://www.datacamp.com/blog/github-copilot-privacy-and-troubleshooting). These are secondary sources, so your security team should confirm against GitHub's own terms.

What we do about it:

- Before any real incident data goes in, ask whoever owns your Copilot contract whether incident data may go to Copilot. Until that answer is yes, Phase 1 uses fixtures and synthetic incidents only.
- A redaction step in the adapter strips secrets, tokens, hostnames and customer identifiers from every prompt.
- Each engineer uses their own Copilot seat, and the organization must enable the CLI policy. The adapter runs a preflight check and refuses to start without a declared credential source.
- Claude Code, our stand-in while building, also only sees fixture data, and each person signs in with their own account or an organization key.
- Every model call logs the CLI version, a prompt hash and token counts.

## Tech stack

Python end to end, with the AI behind one adapter. Anything the old plan said about the Anthropic API or a FastAPI webhook is dropped for now.

| Layer | Choice | Why |
| --- | --- | --- |
| Orchestration | LangGraph: StateGraph, interrupt() for approvals, SqliteSaver with a stable thread ID | Pause, resume and `--incident <id>` come built in |
| Tool transport | MCP servers (runbooks, infra, docs) called from LangGraph nodes | Typed, read-only and citation-checked on the server side. LangGraph keeps state and interrupt() |
| AI provider | Adapter with one method, complete(prompt, schema) returning a dict. Claude Code now, Copilot CLI later | One file changes when we switch. Output is JSON we validate and retry |
| Terminal UI | Typer and Rich | Streaming steps, tables, clean prompts |
| Schemas | Pydantic | Every model reply and tool result is validated |
| Storage | SQLite for checkpoints and the knowledge base (FTS5 search); Postgres with pgvector only if it outgrows SQLite | Zero setup to start |
| Service map | A YAML file loaded with networkx | Neo4j only if this stops being enough |
| Charts | matplotlib, fed by Grafana query data | No image renderer needed |
| Logging | JSONL audit log, trace log, markdown session transcript, all with incident and step IDs | Replay and handoff |
| Tests | pytest and ruff, fixtures for every tool | Evals run in CI |

## Build plan

&#91;embedded content: build plan · 4 phases with exit checks\]

Phase 1 is deliberately small, and it uses fixtures only: no live systems, caches, charts or web search yet. The aim is a loop that works end to end, so you learn LangGraph on something real.

1. A command takes a ticket ID, a pasted alert or a plain-language description, and the Liaison turns it into one incident record (symptom, service, start time, source). Ticket and alert inputs read fixtures.
2. A three-node graph runs deterministic triage, one fixture metrics read, and one model call that must return valid JSON.
3. Every claim in the report cites a tool-output ID. Otherwise the report says "insufficient evidence".
4. The engineer confirms the cause at the terminal, and it is saved to a JSON file.
5. Three fixture incidents with known causes, and a test that the expected component is named.

First two weeks: cap LangGraph study at 3 days, set up the repo with pytest and ruff, build the adapter with a fake model, write the fixtures, then the triage node, the report renderer with golden-file tests, and wire it together. Only then swap in the real model and add the JSONL audit log. Then watch two real on-call sessions with the SRE and adjust. The command-running and redaction code is written test-first, and every change touching the tools folder gets a careful read. CI starts with one macOS runner from week one; Windows and Linux runners are added in Phase 2.

## How we will know it works

An eval is a repeatable test of the copilot's answers. We work at three levels.

- Component evals: does triage flag the right component, does redaction remove every secret, does the command guard refuse everything off the list.
- Replay evals: recorded tool outputs are played back as fixtures. A tool call nobody recorded returns "not recorded" and counts as unanswerable, not as a failure.
- Behavior and safety evals: injected text in a log line, an off-list command request, a case where the right answer is "I don't know", and red-herring dashboards.

Rules that keep the numbers honest:

- Ground truth is labelled by hand from postmortems, because Jira root-cause fields are unreliable.
- Each case gets a knowledge base built only from older incidents, so it cannot see its own answer. The model-response cache is off during evals.
- Start with about 15 cases and run each 3 to 5 times. One case moves the score by about 7 points, so single runs mean little. Seal 5 cases as a holdout we never tune on.
- Use code checks first and an AI judge second. Calibrate the judge against about 30 hand-scored answers before trusting it.
- Measure time to the first useful hypothesis, and compare against a dumb baseline such as keyword search over past tickets.
- Every confirmed real incident becomes a new case.
- Baseline first: run the first 15 cases 3 to 5 times each and report confidence intervals. Thresholds are proposals until measured. Recall@5 gate: 0.80 for v1, 0.90 after shadow.

## Decisions and open questions

Decided so far:

- Learning LangGraph comes first, with a real SRE as the user from the start.
- Read-only copilot; humans act.
- Terminal CLI, provider adapter, Claude Code while building and Copilot as the target.
- Typed tools with closed arguments; our own logged web fetch; no CLI built-in tools.
- Five AI roles, everything else plain code.
- Human-confirmed knowledge-base writes; YAML service map to start; one local SQLite file until the team needs a shared knowledge base.
- Phase 1 is fixture-only.
- MCP servers are added as the tool transport beside LangGraph, with typed read-only tools and server-side citation checks.
- Read-only access uses a separate identity held only by the infra server, not the engineer's own account.
- Specialists are added as area packs, not as new graph code.

Still open:

- [ ] Which two or three components cause most of your incidents? Phase 2 starts there.
- [ ] How good are your Jira tickets, and is there a field for the root cause?
- [ ] Where do logs and metrics live (Prometheus, Loki, Elasticsearch), and are Cassandra and Storm metrics already in Grafana?
- [ ] May incident data go to Copilot? Ask the owner of your Copilot contract. Phase 1 does not depend on it.
- [ ] Where do on-call engineers want the result: Slack, Teams or Jira?
- [ ] Do you have distributed tracing (Jaeger or Tempo) to build the service map automatically?
- [ ] How many past incidents have a postmortem with a written root cause? Unknown, so we assume under 10 and add synthetic cases. The SRE may know.
