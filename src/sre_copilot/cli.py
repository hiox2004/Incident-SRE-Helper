"""Command-line entry point: `sre-copilot investigate <id>` and `sre-copilot trace <id>`."""

import typer

from sre_copilot import events
from sre_copilot.graph import build_graph
from sre_copilot.provider import fake_model_for

app = typer.Typer(help="Terminal copilot for on-call SREs. Advises only; never changes systems.")


def ask_engineer(cause: str) -> bool:
    """The human confirmation step. Nothing is saved unless the engineer says yes."""
    return typer.confirm(f"Confirm this cause and save it? {cause}")


@app.command()
def investigate(incident_id: str) -> None:
    """Run the Phase 1 flow on a saved incident."""
    events.reset(incident_id)
    graph = build_graph(fake_model_for(incident_id), confirm=ask_engineer)
    result = graph.invoke({"incident_id": incident_id})
    report = result["report"]
    typer.echo(f"Likely cause: {report['cause']}")
    for claim in report["claims"]:
        typer.echo(f"  - {claim['text']} [{claim['event_id']}]")
    if result["confirmed"]:
        typer.echo(f"Saved to runs/{incident_id}/confirmed.json")
    else:
        typer.echo("Not confirmed, nothing saved.")


@app.command()
def trace(incident_id: str) -> None:
    """Print the event timeline for one incident."""
    for line in events.trace_lines(incident_id):
        typer.echo(line)


if __name__ == "__main__":
    app()
