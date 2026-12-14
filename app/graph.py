"""The LangGraph email-triage workflow.

    START -> classify
               |-- "other" ---------------> other_response -----------> END
               |                              (ticket + generic reply)
               `-- "tracking" -> extract_tracking_id
                                   |-- no ID ---> no_tracking_response -> END
                                   |              (ticket + generic reply)
                                   `-- ID -> lookup_tracking
                                               |-- no record -> no_tracking_response
                                               `-- record ---> tracking_found_response -> END

Routing is deterministic workflow control; the model is only consulted for the
classification decision. Ticket creation is unconditional application logic in
the nodes that need it, never something the model decides.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .classifier import Classification, Classifier, build_default_classifier
from .config import RESPONSE_TEMPLATES
from .ticketing_service import LocalTicketingClient
from .tracking_id import extract_tracking_id
from .tracking_service import LocalTrackingClient


class EmailState(TypedDict, total=False):
    """State threaded through the graph.

    `events` uses an additive reducer, so each node appends its own trace line
    and the UI can show the path the email actually took.
    """

    email_text: str
    classification: Classification
    classifier_source: str
    tracking_id: str | None
    tracking_record: dict[str, Any] | None
    ticket_id: str | None
    response_text: str
    events: Annotated[list[str], operator.add]


def _ticket_subject(email_text: str, category: str) -> str:
    stripped = (email_text or "").strip()
    first_line = stripped.splitlines()[0] if stripped else "Customer email"
    return f"[{category}] {first_line[:80]}"


def build_graph(
    *,
    classifier: Classifier | None = None,
    tracking_client: Any | None = None,
    ticketing_client: Any | None = None,
):
    """Build and compile the workflow.

    Dependencies are injectable so tests can run the real graph with a fake
    classifier and no network access.
    """
    classifier = classifier or build_default_classifier()
    tracking_client = tracking_client or LocalTrackingClient()
    ticketing_client = ticketing_client or LocalTicketingClient()

    def classify_node(state: EmailState) -> dict:
        result = classifier.classify(state["email_text"])
        return {
            "classification": result.label,
            "classifier_source": result.source,
            "events": [f"Classified as '{result.label}' using {result.source}"],
        }

    def extract_node(state: EmailState) -> dict:
        tracking_id = extract_tracking_id(state["email_text"])
        if tracking_id:
            return {
                "tracking_id": tracking_id,
                "events": [f"Extracted tracking ID '{tracking_id}' from the email"],
            }
        return {
            "tracking_id": None,
            "events": ["No tracking ID found in the email text"],
        }

    def lookup_node(state: EmailState) -> dict:
        tracking_id = state.get("tracking_id")
        record = tracking_client.get(tracking_id) if tracking_id else None
        if record:
            return {
                "tracking_record": record,
                "events": [f"Tracking API returned details for '{tracking_id}'"],
            }
        return {
            "tracking_record": None,
            "events": [f"Tracking API found no details for '{tracking_id}'"],
        }

    def tracking_found_node(state: EmailState) -> dict:
        record = state["tracking_record"] or {}
        text = RESPONSE_TEMPLATES["tracking_found"].format(
            tracking_id=record.get("tracking_id", state.get("tracking_id") or ""),
            carrier=record.get("carrier", "unknown"),
            status=record.get("status", "unknown"),
            last_update=record.get("last_update", "unknown"),
            eta=record.get("eta") or "not available",
            recipient=record.get("recipient") or "customer",
        )
        return {
            "response_text": text,
            "events": ["Sent the templated tracking response"],
        }

    def _log_ticket(state: EmailState, category: str) -> dict:
        ticket = ticketing_client.create(
            subject=_ticket_subject(state["email_text"], category),
            body=state["email_text"],
            category=category,
        )
        return ticket

    def no_tracking_node(state: EmailState) -> dict:
        ticket = _log_ticket(state, "tracking_not_found")
        text = RESPONSE_TEMPLATES["no_tracking_found"].format(ticket_id=ticket["id"])
        return {
            "ticket_id": ticket["id"],
            "response_text": text,
            "events": [
                f"Created ticket {ticket['id']} (category: tracking_not_found)",
                "Sent the generic 'our team will contact you' response",
            ],
        }

    def other_node(state: EmailState) -> dict:
        ticket = _log_ticket(state, "other")
        text = RESPONSE_TEMPLATES["other"].format(ticket_id=ticket["id"])
        return {
            "ticket_id": ticket["id"],
            "response_text": text,
            "events": [
                f"Created ticket {ticket['id']} (category: other)",
                "Sent the generic 'our team will contact you' response",
            ],
        }

    def route_after_classify(state: EmailState) -> Literal["extract_tracking_id", "other_response"]:
        return "extract_tracking_id" if state.get("classification") == "tracking" else "other_response"

    def route_after_extract(state: EmailState) -> Literal["lookup_tracking", "no_tracking_response"]:
        return "lookup_tracking" if state.get("tracking_id") else "no_tracking_response"

    def route_after_lookup(state: EmailState) -> Literal["tracking_found_response", "no_tracking_response"]:
        return "tracking_found_response" if state.get("tracking_record") else "no_tracking_response"

    builder = StateGraph(EmailState)
    builder.add_node("classify", classify_node)
    builder.add_node("extract_tracking_id", extract_node)
    builder.add_node("lookup_tracking", lookup_node)
    builder.add_node("tracking_found_response", tracking_found_node)
    builder.add_node("no_tracking_response", no_tracking_node)
    builder.add_node("other_response", other_node)

    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        route_after_classify,
        {"extract_tracking_id": "extract_tracking_id", "other_response": "other_response"},
    )
    builder.add_conditional_edges(
        "extract_tracking_id",
        route_after_extract,
        {"lookup_tracking": "lookup_tracking", "no_tracking_response": "no_tracking_response"},
    )
    builder.add_conditional_edges(
        "lookup_tracking",
        route_after_lookup,
        {
            "tracking_found_response": "tracking_found_response",
            "no_tracking_response": "no_tracking_response",
        },
    )
    builder.add_edge("tracking_found_response", END)
    builder.add_edge("no_tracking_response", END)
    builder.add_edge("other_response", END)

    return builder.compile()


# --- Process-wide compiled graph -------------------------------------------
# Built lazily so importing the app never requires a configured API key.
_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def set_graph(graph) -> None:
    """Override the process-wide graph. Used by tests and for wiring."""
    global _GRAPH
    _GRAPH = graph


def reset_graph() -> None:
    global _GRAPH
    _GRAPH = None


def run_workflow(email_text: str, graph=None) -> EmailState:
    """Run one email through the workflow and return the final state."""
    return (graph or get_graph()).invoke({"email_text": email_text, "events": []})
