---
name: add-typed-tool
description: Add one read-only tool with closed arguments, a timeout, an output cap and a test. Use when a new data source or check is needed.
---

# Add a typed tool

1. Write one function. Its arguments are a small Pydantic model with fixed types. No free-form strings that become commands.
2. Allow only read verbs. For Kubernetes or cloud: `get`, `list`, `watch`. Anything else is refused.
3. Add a timeout (about 10 seconds) and an output cap. Mark truncated output as `showing N of M lines`.
4. Log the call to the evidence ledger, including refusals.
5. Redact before returning. Never return secret fields.
6. Register the tool name in the catalog. Only catalog names can be called.
7. Write one test that uses a fixture file, not a live system. Add one test that a write verb is refused.
8. Run the `safety-checker` agent on the change, then the `check` skill.

Keep the function under about 30 lines. If it needs more, split by job, not by layer.
