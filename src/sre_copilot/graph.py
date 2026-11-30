"""The incident flow as a LangGraph graph: intake, metrics, triage, report, confirm, save."""

from langgraph.graph import END, START, StateGraph

from sre_copilot import events
from sre_copilot.agents.liaison import intake
from sre_copilot.agents.reporter import build_prompt, check_report
from sre_copilot.knowledge_base import save_confirmed
from sre_copilot.state import GraphState
from sre_copilot.tools.catalog import call_tool
from sre_copilot.triage import triage


def build_graph(model, confirm):
    """Return a runnable graph. `model` has complete(prompt); `confirm(cause)` returns True or False."""

    def intake_node(state: GraphState) -> dict:
        incident = intake(state["incident_id"])
        return {"incident": incident.model_dump()}

    def metrics_node(state: GraphState) -> dict:
        incident_id = state["incident_id"]
        metrics = call_tool("read_metrics", incident_id=incident_id)
        event = events.log(incident_id, "metrics", "read_metrics", "tool_call")
        return {"metrics": metrics, "metrics_event": event}

    def triage_node(state: GraphState) -> dict:
        return {"triage": triage(state["metrics"])}

    def report_node(state: GraphState) -> dict:
        prompt = build_prompt(state["incident"], state["triage"], state["metrics_event"])
        reply = model.complete(prompt)
        events.log(state["incident_id"], "report", "model", "model_call")
        check_report(reply, known_events={state["metrics_event"]})
        return {"report": reply}

    def confirm_node(state: GraphState) -> dict:
        return {"confirmed": confirm(state["report"]["cause"])}

    def save_node(state: GraphState) -> dict:
        if state["confirmed"]:
            save_confirmed(state["incident_id"], state["report"])
        return {}

    builder = StateGraph(GraphState)
    builder.add_node("intake", intake_node)
    builder.add_node("metrics", metrics_node)
    builder.add_node("triage", triage_node)
    builder.add_node("report", report_node)
    builder.add_node("confirm", confirm_node)
    builder.add_node("save", save_node)
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "metrics")
    builder.add_edge("metrics", "triage")
    builder.add_edge("triage", "report")
    builder.add_edge("report", "confirm")
    builder.add_edge("confirm", "save")
    builder.add_edge("save", END)
    return builder.compile()
