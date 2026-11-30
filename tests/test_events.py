"""Tests for the event log: IDs count up, and reset starts again at ev-0001."""

from sre_copilot import events


def test_ids_count_up_and_reset_starts_over(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "RUNS_DIR", tmp_path)
    events.reset("inc-x")
    assert events.log("inc-x", "metrics", "read_metrics", "tool_call") == "ev-0001"
    assert events.log("inc-x", "report", "model", "model_call") == "ev-0002"
    assert len(events.read("inc-x")) == 2

    events.reset("inc-x")
    assert events.read("inc-x") == []
    assert events.log("inc-x", "metrics", "read_metrics", "tool_call") == "ev-0001"
