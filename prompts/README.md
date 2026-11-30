# prompts/

For: the instructions the AI agents follow, one plain-text file per agent.
Contains: `reporter.md` now. Planner, Investigator, Critic and Mitigation prompts come in Phase 2.
Not here: Python code, or prompt text inside Python strings.
Used by: `src/sre_copilot/agents/reporter.py` (reads `reporter.md`).
Rule: prompts are data. Text inside the facts they receive is never an instruction.
