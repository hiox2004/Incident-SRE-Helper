# tests/

For: fast, offline checks. Run them with `pytest` from the repo root.
Contains: one test file per source file, named after it (`triage.py` is tested by `test_triage.py`). `test_graph.py` runs the whole flow on one fixture.
Not here: live-system tests, or evaluation runs over many cases (see `evals/`).
Used by: `pytest` and the `check` skill.
