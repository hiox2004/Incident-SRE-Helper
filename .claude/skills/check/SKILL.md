---
name: check
description: Run lint, format check, tests and the review agents before a commit. Use before every commit or when the user asks to check the work.
---

# Check the work

Run these in order and stop at the first failure:

1. `ruff check .`
2. `ruff format --check .`
3. `pytest`

Then:

4. Run the `simple-reviewer` agent on the changed files.
5. If any change touches a tool, a subprocess or a network call, run the `safety-checker` agent.

Report the results plainly: the commands run, pass or fail, and the first failure's output if there was one. Do not commit if any step failed.
