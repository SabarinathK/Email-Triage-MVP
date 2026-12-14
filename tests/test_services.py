"""The dummy tracking and ticketing stores."""

from __future__ import annotations

from app import ticketing_service, tracking_service


# --- tracking --------------------------------------------------------------


def test_create_and_read_tracking_record(temp_db):
    created = tracking_service.upsert_record(
        tracking_id="TRKABC123",
        carrier="TestCarrier",
        status="In transit",
        last_update="2026-12-01T10:00:00+00:00",
        eta="2026-12-05",
        recipient="Ada",
    )
    assert created["tracking_id"] == "TRKABC123"
    assert created["created_at"]

    fetched = tracking_service.get_record("TRKABC123")
    assert fetched is not None
    assert fetched["carrier"] == "TestCarrier"
    assert fetched["eta"] == "2026-12-05"


def test_upsert_replaces_an_existing_record(temp_db):
    tracking_service.upsert_record(
        tracking_id="TRKDUP01", carrier="A", status="In transit", last_update="t1"
    )
    tracking_service.upsert_record(
        tracking_id="TRKDUP01", carrier="A", status="Delivered", last_update="t2"
    )

    record = tracking_service.get_record("TRKDUP01")
    assert record["status"] == "Delivered"
    assert len(tracking_service.list_records()) == 1


def test_read_missing_tracking_record_returns_none(temp_db):
    assert tracking_service.get_record("TRKNOPE00") is None


def test_seed_records_is_idempotent(temp_db):
    tracking_service.seed_records()
    tracking_service.seed_records()
    assert len(tracking_service.list_records()) == len(tracking_service.SEED_RECORDS)


# --- ticketing -------------------------------------------------------------


def test_create_and_read_ticket(temp_db):
    created = ticketing_service.create_ticket(
        subject="[other] Refund please", body="full email body", category="other"
    )
    assert created["id"].startswith("TKT-")
    assert created["status"] == "open"

    fetched = ticketing_service.get_ticket(created["id"])
    assert fetched is not None
    assert fetched["subject"] == "[other] Refund please"
    assert fetched["body"] == "full email body"


def test_ticket_ids_are_unique(temp_db):
    first = ticketing_service.create_ticket(subject="a", body="a", category="other")
    second = ticketing_service.create_ticket(subject="b", body="b", category="other")
    assert first["id"] != second["id"]


def test_read_missing_ticket_returns_none(temp_db):
    assert ticketing_service.get_ticket("TKT-DOESNOTEXIST") is None


def test_list_tickets_is_newest_first(temp_db):
    first = ticketing_service.create_ticket(subject="first", body="a", category="other")
    second = ticketing_service.create_ticket(subject="second", body="b", category="other")

    listed = ticketing_service.list_tickets()
    assert [t["id"] for t in listed][:2] == [second["id"], first["id"]]
