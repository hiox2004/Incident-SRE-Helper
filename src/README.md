# src/

For: the source code. Everything the `sre-copilot` command runs lives under `sre_copilot/`.
Contains: the `sre_copilot` package only.
Not here: prompts, fixtures, tests or evaluation scripts. Those have their own folders at the repo root.
Used by: `pip install -e ".[dev]"` (setuptools finds the package here).
