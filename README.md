# Incident-SRE-Helper

A terminal copilot for on-call SREs. You give it a ticket, alert or plain description. It reads runbooks, dashboards and past incidents, narrows down the likely cause with evidence, and suggests safe next steps.

It never changes anything on your systems. Humans act; the copilot advises.

## Status

Phase 1 in progress: fixtures only, no live systems.

## Folder map

| Folder | What it is for |
| --- | --- |
| `docs/` | The plan, the agent reference and the research. Start with the plan. |
| `prompts/` | One plain-text prompt per AI agent. |
| `fixtures/` | Saved tickets, metrics and known-cause incidents. Never live data. |
| `src/sre_copilot/` | The program: CLI, graph, agents, tools. |
| `tests/` | Pytest tests, one file per source file. |
| `evals/` | Scoring runs over the fixture incidents. |
| `runs/` | Per-incident output: event log and report. Gitignored. |
| `.claude/` | Rules and helpers for working with Claude Code. |

Each folder has its own `README.md` that says what belongs there.

## Working on it

```
pip install -e ".[dev]"
ruff check .
pytest
sre-copilot investigate inc-001
sre-copilot trace inc-001
python evals/run_evals.py
```
