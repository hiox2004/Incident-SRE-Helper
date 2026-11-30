---
name: add-area-pack
description: Add a new specialist area (for example Kafka or Cassandra) as a folder with a YAML pack, fixtures and eval cases. Use when the user asks to add a specialist or debugging area.
---

# Add an area pack

An area is configuration, not code. The Investigator agent reads the pack.

1. Create `areas/<name>/area.yaml`. Use the skeleton in `docs/agents.md` ("Area pack file format"). Keep it under 25 lines.
2. Name only tools that exist in the tool catalog. If a tool is missing, use the `add-typed-tool` skill first.
3. Add at least 3 cases under `fixtures/<name>/`. Each case is a saved incident with a known cause.
4. Add one test in `tests/` that loads the pack and checks the expected component is named.
5. Work through the gate checklist in `docs/agents.md` ("Gate checklist: enabling an area"). Do not mark the area enabled until every box is ticked.
6. Run the `check` skill.

Do not add Python code for the area. If the pack cannot express what you need, stop and ask.
