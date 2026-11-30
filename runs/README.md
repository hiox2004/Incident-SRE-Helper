# runs/

For: output from each investigation, one folder per incident.
Contains, per incident: `events.jsonl` (every tool and model call, with IDs such as `ev-0001`), and `confirmed.json` once an engineer confirms the cause.
Not here: source code, fixtures, or anything you want to keep in git. This folder is gitignored.
Written by: `events.py` and `knowledge_base.py`.
Read by: `sre-copilot trace <incident-id>`.
Each new `investigate` run starts its log again at `ev-0001`.
