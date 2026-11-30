# src/sre_copilot/

For: the program itself. Read this file first to see how the pieces fit.

The flow, in order (see `graph.py`):

1. `agents/liaison.py` reads the ticket into an `Incident`.
2. `tools/metrics.py` (called through `tools/catalog.py`) reads the metrics. Logged as `ev-0001`.
3. `triage.py` computes the peak and the change point. Plain code, no model.
4. `agents/reporter.py` builds the prompt; `provider.py` calls the model; the reply is checked.
5. The engineer confirms in `cli.py`. Only then does `knowledge_base.py` save.

Every step that calls a tool or the model appends to `events.py`'s log.

Files:
- `cli.py`: the commands `investigate` and `trace`.
- `graph.py`: the LangGraph wiring only.
- `state.py`: the `Incident` record and the graph state keys.
- `events.py`: the per-incident event log.
- `limits.py`: every hard cap, as constants.
- `provider.py`: the one place the model is called (fake model for now).
- `triage.py`: numeric checks, plain code.
- `knowledge_base.py`: saves confirmed reports (JSON now, SQLite later).

Not here: prompts (see `prompts/`), fixtures (see `fixtures/`), or tests (see `tests/`).
Run from the repo root, because paths such as `fixtures/` are relative to it.
