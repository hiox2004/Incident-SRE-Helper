"""Checks for one eval run: the component is named, every claim cites an event, and a 95% interval."""

import math


def score_run(expected: dict, report: dict) -> bool:
    """True if the cause names the expected component and every claim cites an event ID."""
    cause = report.get("cause", "").lower()
    component_named = expected["component"].lower() in cause
    claims = report.get("claims") or []
    every_claim_cited = bool(claims) and all(claim.get("event_id") for claim in claims)
    return component_named and every_claim_cited


def wilson_interval(passes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a pass rate. Works with small counts."""
    if total == 0:
        return (0.0, 0.0)
    rate = passes / total
    denominator = 1 + z * z / total
    centre = (rate + z * z / (2 * total)) / denominator
    spread = z * math.sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - spread), min(1.0, centre + spread))
