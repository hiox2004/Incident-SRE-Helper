# fixtures/incidents/inc-001/

For: one known-cause incident: checkout-api 5xx errors after a deploy.
Contains: `ticket.json` (the ticket), `metrics.json` (the 5xx series), `model_reply.json` (the fake model's reply), `expected.yaml` (the known cause; holdout false).
Not here: real incident data.
Used by: `tests/test_graph.py` and `evals/run_evals.py`.
