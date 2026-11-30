# src/sre_copilot/agents/

For: one file per AI role (or per role that will be one).
Contains now: `liaison.py` (reads a ticket; no model call yet), `reporter.py` (builds the prompt and checks the reply).
Not here: tool code (see `tools/`) or plain code steps such as triage (see `triage.py`).
Used by: `graph.py`.
Phase 2 adds: planner, investigator, critic, mitigation. The investigator runs once per area pack.
