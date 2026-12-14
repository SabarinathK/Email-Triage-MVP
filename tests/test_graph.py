"""The workflow: all four routes through the graph, plus its side effects."""

from __future__ import annotations

from app import ticketing_service
from app.classifier import RuleClassifier
from app.graph import build_graph
from tests.helpers import graph_for


def run(label, email_text):
    return graph_for(label).invoke({"email_text": email_text, "events": []})


# --- route 1: tracking, ID known to the tracking API ----------------------


def test_tracking_email_with_known_id_returns_details(seeded_db):
    state = run("tracking", "Where is my parcel? The tracking number is TRK123456")

    assert state["classification"] == "tracking"
    assert state["tracking_id"] == "TRK123456"
    assert state["tracking_record"]["carrier"] == "SwiftShip"
    # The happy path must not raise a ticket.
    assert state.get("ticket_id") is None
    assert "In transit" in state["response_text"]
    assert "SwiftShip" in state["response_text"]


def test_tracking_lookup_is_case_insensitive(seeded_db):
    state = run("tracking", "any news on trk-123456 ?")
    assert state["tracking_id"] == "TRK123456"
    assert state["tracking_record"] is not None


# --- route 2: tracking, but no ID in the email ---------------------------


def test_tracking_email_without_id_creates_ticket(seeded_db):
    state = run("tracking", "My parcel is very late and I have no tracking number.")

    assert state.get("tracking_id") is None
    assert state.get("tracking_record") is None
    assert state["ticket_id"].startswith("TKT-")
    assert state["ticket_id"] in state["response_text"]

    ticket = ticketing_service.get_ticket(state["ticket_id"])
    assert ticket is not None
    assert ticket["category"] == "tracking_not_found"


# --- route 3: tracking, ID present but unknown to the API ----------------


def test_tracking_email_with_unknown_id_creates_ticket(seeded_db):
    state = run("tracking", "Please check tracking number TRK999999 for me.")

    assert state["tracking_id"] == "TRK999999"
    assert state.get("tracking_record") is None
    assert state["ticket_id"].startswith("TKT-")

    ticket = ticketing_service.get_ticket(state["ticket_id"])
    assert ticket["category"] == "tracking_not_found"


# --- route 4: not a tracking email --------------------------------------


def test_non_tracking_email_creates_ticket(seeded_db):
    state = run("other", "I would like a refund for last month's invoice.")

    assert state["classification"] == "other"
    assert state.get("tracking_id") is None
    assert state["ticket_id"].startswith("TKT-")

    ticket = ticketing_service.get_ticket(state["ticket_id"])
    assert ticket is not None
    assert ticket["category"] == "other"
    assert "contact you" in state["response_text"]


def test_non_tracking_email_does_not_touch_the_tracking_api(seeded_db):
    state = run("other", "Do you sell gift cards?")
    assert state.get("tracking_record") is None
    assert not any("Tracking API" in event for event in state["events"])


# --- trace -----------------------------------------------------------------


def test_trace_records_the_path_taken(seeded_db):
    state = run("tracking", "Tracking TRK123456 please")

    assert any("Classified as 'tracking'" in e for e in state["events"])
    assert any("Tracking API returned details" in e for e in state["events"])
    assert not any("Created ticket" in e for e in state["events"])


def test_trace_shows_no_id_branch(seeded_db):
    state = run("tracking", "my parcel is missing")
    assert any("No tracking ID found" in e for e in state["events"])
    assert any("Created ticket" in e for e in state["events"])


# --- whole pipeline with the real rule classifier (no LLM) ---------------


def test_end_to_end_with_rule_classifier(seeded_db):
    graph = build_graph(classifier=RuleClassifier())
    state = graph.invoke(
        {"email_text": "Hi, my parcel is late. Tracking number TRK123456.", "events": []}
    )

    assert state["classification"] == "tracking"
    assert state["classifier_source"] == "rules"
    assert "In transit" in state["response_text"]


def test_end_to_end_rule_classifier_routes_refunds_to_a_ticket(seeded_db):
    graph = build_graph(classifier=RuleClassifier())
    state = graph.invoke({"email_text": "I want a refund please.", "events": []})

    assert state["classification"] == "other"
    assert state["ticket_id"].startswith("TKT-")
