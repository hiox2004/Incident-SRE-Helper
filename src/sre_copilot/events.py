"""Append-only event log per incident: runs/<incident-id>/events.jsonl. Read by trace and tests."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

RUNS_DIR = Path("runs")


def _path(incident_id: str) -> Path:
    return RUNS_DIR / incident_id / "events.jsonl"


def reset(incident_id: str) -> None:
    """Delete the old log so each run starts at ev-0001."""
    path = _path(incident_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()


def log(incident_id: str, step: str, source: str, kind: str, args: dict | None = None) -> str:
    """Append one event and return its ID, such as ev-0003."""
    path = _path(incident_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    event_id = f"ev-{len(read(incident_id)) + 1:04d}"
    event = {
        "id": event_id,
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "incident_id": incident_id,
        "step": step,
        "kind": kind,
        "tool_or_model": source,
        "args_hash": _hash(args or {}),
    }
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event) + "\n")
    return event_id


def read(incident_id: str) -> list[dict]:
    """Return every event logged for one incident, in order."""
    path = _path(incident_id)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def trace_lines(incident_id: str) -> list[str]:
    """One printable line per event, for `sre-copilot trace`."""
    return [
        f"{e['id']}  {e['time']}  {e['step']:<10} {e['kind']:<10} {e['tool_or_model']}"
        for e in read(incident_id)
    ]


def _hash(args: dict) -> str:
    text = json.dumps(args, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
