"""The one place the model is called. Phase 1 uses a fake model that returns a saved reply."""

import json
from pathlib import Path

FIXTURES = Path("fixtures/incidents")


class FakeModel:
    """Returns the saved reply for one fixture. The real adapter will expose the same complete()."""

    def __init__(self, reply: dict):
        self._reply = reply

    def complete(self, prompt: str) -> dict:
        """Ignore the prompt and return a fresh copy of the saved reply."""
        return json.loads(json.dumps(self._reply))


def fake_model_for(incident_id: str) -> FakeModel:
    """Build the fake model from this incident's model_reply.json."""
    path = FIXTURES / incident_id / "model_reply.json"
    return FakeModel(json.loads(path.read_text(encoding="utf-8")))
