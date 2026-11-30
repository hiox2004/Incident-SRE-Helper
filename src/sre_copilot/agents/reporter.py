"""Reporter: builds the prompt for the model and checks the reply. Every claim must cite an event."""

import json
from pathlib import Path

PROMPT_FILE = Path("prompts/reporter.md")


def build_prompt(incident: dict, triage_result: dict, metrics_event: str) -> str:
    """Join the reporter instructions with this incident's facts."""
    facts = {"incident": incident, "triage": triage_result, "metrics_event": metrics_event}
    return PROMPT_FILE.read_text(encoding="utf-8") + "\n\nFACTS:\n" + json.dumps(facts, indent=2)


def check_report(report: dict, known_events: set[str]) -> None:
    """Raise if the reply has no cause, no claims, or a claim citing an unknown event."""
    if not report.get("cause"):
        raise ValueError("report has no cause")
    claims = report.get("claims") or []
    if not claims:
        raise ValueError("report has no claims")
    for claim in claims:
        if claim.get("event_id") not in known_events:
            raise ValueError(f"claim cites unknown event: {claim.get('event_id')}")
