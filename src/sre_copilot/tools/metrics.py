"""Read one saved metrics series for an incident. Read-only; reads a fixture file, never a live system."""

import json

from sre_copilot.limits import OUTPUT_POINT_CAP
from sre_copilot.provider import FIXTURES


def read_metrics(incident_id: str) -> dict:
    """Return the saved panel name and its points, capped at OUTPUT_POINT_CAP."""
    data = json.loads((FIXTURES / incident_id / "metrics.json").read_text(encoding="utf-8"))
    points = data["points"]
    return {
        "panel": data["panel"],
        "points": points[:OUTPUT_POINT_CAP],
        "truncated": len(points) > OUTPUT_POINT_CAP,
    }
