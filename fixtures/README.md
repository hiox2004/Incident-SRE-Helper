# fixtures/

For: saved data the tests and evals use in place of live systems.
Contains: `incidents/`, one folder per known-cause incident.
Not here: real incident data, secrets, or tokens. Fixtures are public and must be safe to publish.
Used by: `provider.py` (model replies), `tools/metrics.py` (metrics), `agents/liaison.py` (tickets), `evals/`, `tests/`.
Rule: the code reads these files; it never writes to them.
