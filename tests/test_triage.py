"""Tests for triage: peak value and when the change started."""

from sre_copilot.triage import triage


def test_finds_peak_and_change_point():
    metrics = {
        "panel": "errors",
        "points": [
            {"t": "14:00", "value": 1.0},
            {"t": "14:05", "value": 1.5},
            {"t": "14:10", "value": 4.0},
        ],
    }
    result = triage(metrics)
    assert result["peak"] == 4.0
    assert result["change_started_at"] == "14:10"
    assert result["severity"] == "high"


def test_flat_series_is_normal():
    metrics = {
        "panel": "errors",
        "points": [{"t": "14:00", "value": 1.0}, {"t": "14:05", "value": 1.1}],
    }
    result = triage(metrics)
    assert result["change_started_at"] is None
    assert result["severity"] == "normal"
