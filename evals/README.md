# evals/

For: measuring how well the copilot does over the known-cause fixtures.
Contains: `run_evals.py` (runs every case several times and prints pass rates with 95% intervals), `scoring.py` (the checks and the interval maths), `results/` (run output, gitignored).
Not here: the cases themselves (they live in `fixtures/incidents/`) or unit tests (see `tests/`).
Used by: `python evals/run_evals.py` from the repo root.
Rule: holdout cases are reported in their own section and are never used to tune the code.
Phase 1 note: the fake model returns fixed replies, so these scores check the plumbing, not the AI. Real scores need the real model.
