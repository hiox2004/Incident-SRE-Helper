# fixtures/incidents/inc-002/

For: one known-cause incident: payments time out because a database connection pool is exhausted.
Contains: `ticket.json`, `metrics.json` (pool wait series), `model_reply.json`, `expected.yaml` (holdout false).
Not here: real incident data.
Used by: `tests/test_graph.py` and `evals/run_evals.py`.
