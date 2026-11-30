# Incident-SRE-Helper

A terminal copilot for on-call SREs. You give it a ticket, alert or plain description. It reads runbooks, dashboards and past incidents, narrows down the likely cause with evidence, and suggests safe next steps.

It never changes anything on your systems. Humans act; the copilot advises.

## Status

Design phase. Phase 1 (fixtures only) has not started.

## Where things are

- `docs/Incident-SRE-Helper Project Plan.md`: scope and decisions. Start here.
- `docs/agents.md`: the agents, tools and area packs.
- `docs/rag-research/`: the research behind the retrieval and safety design.
- `.claude/`: rules and helpers for working with Claude Code.

## Working on it

```
pip install -e ".[dev]"
ruff check .
pytest
```
