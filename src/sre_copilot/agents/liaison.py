"""Liaison: turns a saved ticket into one incident record. Phase 1 reads fixtures; no model call yet."""

import json

from sre_copilot.provider import FIXTURES
from sre_copilot.state import Incident


def intake(incident_id: str) -> Incident:
    """Read the saved ticket for this incident and check it has the required fields."""
    path = FIXTURES / incident_id / "ticket.json"
    return Incident(**json.loads(path.read_text(encoding="utf-8")))
