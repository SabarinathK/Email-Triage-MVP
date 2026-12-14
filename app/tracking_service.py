"""Dummy tracking API.

Stands in for a real carrier/tracking service. It is a plain SQLite-backed
store plus a `LocalTrackingClient` that the workflow calls. To move to a real
service later, write an HTTP-backed client with the same `get()` method and
inject it into `build_graph()` - no graph changes required.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .db import connect

_COLUMNS = "tracking_id, carrier, status, last_update, eta, recipient, created_at"

# Seeded so both branches of the workflow are demonstrable out of the box.
# The IDs match the patterns in config.TRACKING_ID_PATTERNS.
SEED_RECORDS: tuple[dict[str, str], ...] = (
    {
        "tracking_id": "TRK123456",
        "carrier": "SwiftShip",
        "status": "In transit",
        "last_update": "2026-12-11T09:24:00+00:00",
        "eta": "2026-12-16",
        "recipient": "Sample Customer",
    },
    {
        "tracking_id": "1Z999AA10123456784",
        "carrier": "UPS",
        "status": "Out for delivery",
        "last_update": "2026-12-13T06:02:00+00:00",
        "eta": "2026-12-13",
        "recipient": "Sample Customer",
    },
    {
        "tracking_id": "9400111899223197428490",
        "carrier": "USPS",
        "status": "Delivered",
        "last_update": "2026-12-09T15:47:00+00:00",
        "eta": "2026-12-09",
        "recipient": "Sample Customer",
    },
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_dict(row) -> dict:
    return dict(row)


def upsert_record(
    *,
    tracking_id: str,
    carrier: str,
    status: str,
    last_update: str,
    eta: str | None = None,
    recipient: str | None = None,
) -> dict:
    """Create or replace a tracking record. Returns the stored row."""
    created_at = _now()
    with connect() as conn:
        conn.execute(
            f"""
            INSERT INTO tracking_records ({_COLUMNS})
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(tracking_id) DO UPDATE SET
                carrier = excluded.carrier,
                status = excluded.status,
                last_update = excluded.last_update,
                eta = excluded.eta,
                recipient = excluded.recipient
            """,
            (tracking_id, carrier, status, last_update, eta, recipient, created_at),
        )
    record = get_record(tracking_id)
    assert record is not None  # just written
    return record


def get_record(tracking_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM tracking_records WHERE tracking_id = ?",
            (tracking_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_records(limit: int = 100) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM tracking_records ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_dict(row) for row in rows]


def seed_records() -> int:
    """Insert the sample records. Idempotent. Returns how many were written."""
    for record in SEED_RECORDS:
        upsert_record(**record)  # type: ignore[arg-type]
    return len(SEED_RECORDS)


class LocalTrackingClient:
    """In-process tracking client used by the workflow."""

    def get(self, tracking_id: str) -> dict | None:
        return get_record(tracking_id)
