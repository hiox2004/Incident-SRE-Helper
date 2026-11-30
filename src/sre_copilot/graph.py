"""The incident flow as a LangGraph graph: intake, metrics, triage, report, confirm, save.

HOW TO READ THIS FILE
---------------------
LangGraph runs a "graph": a set of named steps (nodes) connected by arrows (edges).
Every node is a plain Python function. It receives the shared state (a dict), does one job,
and returns only the keys it wants to change. LangGraph merges that into the state, then
follows the arrow to the next node.

So the whole investigation is:
    START -> intake -> metrics -> triage -> report -> confirm -> save -> END

Each node reads what earlier nodes left in the state, and writes its own result back.
The state's shape is defined in state.py (GraphState).
"""

from langgraph.graph import END, START, StateGraph

from sre_copilot import events
from sre_copilot.agents.liaison import intake
from sre_copilot.agents.reporter import build_prompt, check_report
from sre_copilot.knowledge_base import save_confirmed
from sre_copilot.state import GraphState
from sre_copilot.tools.catalog import call_tool
from sre_copilot.triage import triage


# `build_graph` takes its two outside dependencies as arguments instead of importing them.
# - model:   anything with a complete(prompt) method. Today it is the fake model; later the
#            real one. Passing it in means tests can swap it without touching this file.
# - confirm: a function that asks the engineer yes or no. The CLI passes a real prompt; the
#            evals pass "always yes"; tests pass "always no" to check nothing is saved.
def build_graph(model, confirm):
    """Return a runnable graph. `model` has complete(prompt); `confirm(cause)` returns True or False."""

    # Each node below is a closure: an inner function that can see `model` and `confirm`
    # from the outer function. That is why they are defined inside build_graph.
    #
    # Rule for every node: take `state`, return a dict of the keys to update.
    # Returning {} means "changed nothing".

    def intake_node(state: GraphState) -> dict:
        # Step 1. Read the saved ticket and turn it into an Incident record.
        # No model and no tool call here, so nothing is logged.
        incident = intake(state["incident_id"])
        return {"incident": incident.model_dump()}

    def metrics_node(state: GraphState) -> dict:
        # Step 2. Read the metrics through the tool catalog, never by calling the file directly.
        # The catalog refuses any tool name it does not list, which is the safety boundary.
        incident_id = state["incident_id"]
        metrics = call_tool("read_metrics", incident_id=incident_id)
        # Every tool call is written to the event log. The returned ID (ev-0001) is what
        # claims cite later, so the report can be traced back to this exact read.
        event = events.log(incident_id, "metrics", "read_metrics", "tool_call")
        return {"metrics": metrics, "metrics_event": event}

    def triage_node(state: GraphState) -> dict:
        # Step 3. Plain Python maths on the numbers: peak, and when the change started.
        # No model here. Numbers first, then the model gets the summary.
        return {"triage": triage(state["metrics"])}

    def report_node(state: GraphState) -> dict:
        # Step 4. The only model call in Phase 1.
        # Order matters:
        #   a) build the prompt from the facts gathered so far,
        #   b) ask the model,
        #   c) log the call (so the trace shows it happened),
        #   d) check the reply before it is allowed to move on.
        prompt = build_prompt(state["incident"], state["triage"], state["metrics_event"])
        reply = model.complete(prompt)
        events.log(state["incident_id"], "report", "model", "model_call")
        # check_report raises an error if the reply has no cause, no claims, or a claim
        # citing an event ID that does not exist. A bad reply stops the run here.
        check_report(reply, known_events={state["metrics_event"]})
        return {"report": reply}

    def confirm_node(state: GraphState) -> dict:
        # Step 5. The human gate. Nothing below this point saves anything unless this is True.
        # In Phase 2 this will become a LangGraph interrupt() so the run can pause and resume.
        return {"confirmed": confirm(state["report"]["cause"])}

    def save_node(state: GraphState) -> dict:
        # Step 6. Save only a confirmed cause. A declined cause leaves no trace in the
        # knowledge base, so a wrong guess never becomes a "lesson".
        if state["confirmed"]:
            save_confirmed(state["incident_id"], state["report"])
        return {}

    # -- Wiring: the graph's shape ------------------------------------------------------
    # StateGraph(GraphState) tells LangGraph which keys exist in the state.
    builder = StateGraph(GraphState)

    # add_node(name, function): register a step. The name is what edges refer to.
    builder.add_node("intake", intake_node)
    builder.add_node("metrics", metrics_node)
    builder.add_node("triage", triage_node)
    builder.add_node("report", report_node)
    builder.add_node("confirm", confirm_node)
    builder.add_node("save", save_node)

    # add_edge(from, to): after `from` finishes, run `to` next.
    # START and END are LangGraph's built-in entry and exit points.
    # This is a straight line, with no branches and no loops yet. Phase 2 adds the
    # critic loop here, where the critic can send the run back to the investigator.
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "metrics")
    builder.add_edge("metrics", "triage")
    builder.add_edge("triage", "report")
    builder.add_edge("report", "confirm")
    builder.add_edge("confirm", "save")
    builder.add_edge("save", END)

    # compile() checks the wiring (for example, no node is missing) and returns the runnable.
    return builder.compile()
