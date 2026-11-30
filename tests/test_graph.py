"""End-to-end test of the Phase 1 graph on one fixture, with the fake model and a yes answer."""

from sre_copilot import events
from sre_copilot.graph import build_graph
from sre_copilot.provider import fake_model_for


def test_confirmed_run_logs_events_and_saves_report(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "RUNS_DIR", tmp_path)
    events.reset("inc-001")
    graph = build_graph(fake_model_for("inc-001"), confirm=lambda cause: True)

    result = graph.invoke({"incident_id": "inc-001"})

    assert result["confirmed"] is True
    assert "checkout-api" in result["report"]["cause"]
    assert [e["kind"] for e in events.read("inc-001")] == ["tool_call", "model_call"]
    assert (tmp_path / "inc-001" / "confirmed.json").exists()


def test_declined_run_saves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(events, "RUNS_DIR", tmp_path)
    events.reset("inc-002")
    graph = build_graph(fake_model_for("inc-002"), confirm=lambda cause: False)

    result = graph.invoke({"incident_id": "inc-002"})

    assert result["confirmed"] is False
    assert not (tmp_path / "inc-002" / "confirmed.json").exists()
