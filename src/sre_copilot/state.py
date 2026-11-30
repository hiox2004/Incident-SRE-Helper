"""The incident record (from the ticket) and the state passed between graph nodes."""

from typing import TypedDict

from pydantic import BaseModel


class Incident(BaseModel):
    """One incident as the Liaison records it from a ticket."""

    id: str
    symptom: str
    service: str
    start_time: str
    source: str


class GraphState(TypedDict, total=False):
    """Everything the graph nodes read and write. Each key is set by one node."""

    incident_id: str
    incident: dict
    metrics: dict
    metrics_event: str
    triage: dict
    report: dict
    confirmed: bool
