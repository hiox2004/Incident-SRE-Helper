# fixtures/incidents/

For: one folder per incident with a known cause. Each one is both a test input and an eval case.
Contains, per incident (`inc-001` is the example):
- `ticket.json`: the saved ticket (id, symptom, service, start_time, source).
- `metrics.json`: the saved metrics panel the metrics tool returns.
- `model_reply.json`: the reply the fake model gives. It must cite event IDs that the run creates (the metrics read is `ev-0001`).
- `expected.yaml`: the component that should be named, the known cause, the area, and `holdout: true|false`.

Holdout cases are never tuned on. Mark one `holdout: true` when you want it to stay sealed.
Not here: real incidents with customer data.
Used by: `tests/test_graph.py` and `evals/run_evals.py`.
