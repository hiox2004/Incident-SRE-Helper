# src/sre_copilot/tools/

For: the data sources the graph may read. Every tool is typed, read-only, and reads a fixture in Phase 1.
Contains: `catalog.py` (the only list of tools the graph may call), `metrics.py` (one saved metrics series).
Not here: anything that writes to a system, runs a shell command, or builds a command string.
Used by: `graph.py` (through `call_tool`).
To add a tool: write one function here, add it to `TOOLS` in `catalog.py`, and add a test. See the `add-typed-tool` skill in `.claude/`.
