"""Plain code, not an agent: numeric checks on the metrics before any model call."""


def triage(metrics: dict) -> dict:
    """Return the peak value and the first time the series rose above twice its start level."""
    points = metrics["points"]
    start = points[0]["value"]
    peak = max(point["value"] for point in points)
    change_at = next((p["t"] for p in points if p["value"] > 2 * start), None)
    return {
        "panel": metrics["panel"],
        "peak": peak,
        "change_started_at": change_at,
        "severity": "high" if change_at else "normal",
    }
