"""HTTP surface: the htmx UI, the JSON workflow endpoint, and the dummy APIs."""

from __future__ import annotations


# --- UI --------------------------------------------------------------------


def test_index_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Email Triage MVP" in response.text


def test_process_returns_result_partial(client):
    response = client.post(
        "/process", data={"email_text": "Where is my parcel? Tracking TRK123456"}
    )
    assert response.status_code == 200
    assert "SwiftShip" in response.text
    assert "In transit" in response.text
    assert "Workflow trace" in response.text


def test_process_with_blank_email_is_rejected(client):
    response = client.post("/process", data={"email_text": "   "})
    assert response.status_code == 400
    assert "Please paste an email" in response.text


def test_tickets_partial_renders(client):
    response = client.get("/tickets")
    assert response.status_code == 200
    assert "No tickets yet" in response.text


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# --- workflow as JSON ------------------------------------------------------


def test_api_process_returns_json(client):
    response = client.post(
        "/api/process", data={"email_text": "Where is my parcel? Tracking TRK123456"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["classification"] == "tracking"
    assert payload["tracking_id"] == "TRK123456"
    assert payload["tracking_record"]["status"] == "In transit"
    assert payload["ticket_id"] is None
    assert payload["events"]


# --- dummy tracking API ----------------------------------------------------


def test_tracking_api_create_then_read(client):
    created = client.post(
        "/api/tracking",
        json={
            "tracking_id": "TRK777888",
            "carrier": "TestCarrier",
            "status": "In transit",
            "last_update": "2026-12-12T08:00:00+00:00",
            "eta": "2026-12-18",
            "recipient": "Ada",
        },
    )
    assert created.status_code == 201
    assert created.json()["tracking_id"] == "TRK777888"

    fetched = client.get("/api/tracking/TRK777888")
    assert fetched.status_code == 200
    assert fetched.json()["carrier"] == "TestCarrier"


def test_tracking_api_404_for_unknown_id(client):
    response = client.get("/api/tracking/TRKNOSUCH1")
    assert response.status_code == 404


def test_tracking_api_lists_seeded_records(client):
    response = client.get("/api/tracking")
    assert response.status_code == 200
    ids = {record["tracking_id"] for record in response.json()}
    assert "TRK123456" in ids


# --- dummy ticketing API ---------------------------------------------------


def test_ticketing_api_create_then_read(client):
    created = client.post(
        "/api/tickets",
        json={"subject": "[other] Help", "body": "please help", "category": "other"},
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]
    assert ticket_id.startswith("TKT-")

    fetched = client.get(f"/api/tickets/{ticket_id}")
    assert fetched.status_code == 200
    assert fetched.json()["category"] == "other"


def test_ticketing_api_404_for_unknown_id(client):
    response = client.get("/api/tickets/TKT-NOPE0000")
    assert response.status_code == 404


def test_workflow_ticket_is_visible_through_the_api(client):
    """An email that needs a human must leave a ticket the API can read."""
    client.post("/process", data={"email_text": "my parcel is late, no tracking id"})

    listed = client.get("/api/tickets").json()
    assert listed, "expected the workflow to have created a ticket"
    assert listed[0]["category"] == "tracking_not_found"
