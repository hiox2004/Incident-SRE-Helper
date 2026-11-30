"""Saves a human-confirmed cause to runs/<id>/confirmed.json. Nothing is saved before confirmation."""

import json
from pathlib import Path

from sre_copilot import events


def save_confirmed(incident_id: str, report: dict) -> Path:
    """Write the confirmed report next to the event log and return its path."""
    folder = events.RUNS_DIR / incident_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "confirmed.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path
