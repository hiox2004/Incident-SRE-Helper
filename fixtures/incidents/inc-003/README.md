# fixtures/incidents/inc-003/

For: one known-cause incident: search latency doubles after an index rebuild. This is a holdout case.
Contains: `ticket.json`, `metrics.json` (p95 latency series), `model_reply.json`, `expected.yaml` (holdout true, so it is reported separately and never used for tuning).
Not here: real incident data.
Used by: `evals/run_evals.py` (holdout section only).
