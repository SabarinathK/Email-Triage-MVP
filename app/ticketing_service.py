"""Dummy ticketing system.

Stands in for a real helpdesk product (Zendesk, Jira Service Management, ...).
Exposes create/read over SQLite plus a `LocalTicketingClient` for the workflow.
Swap in an HTTP client with the same `create()` signature to talk to the real
system.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from .db import connect

_COLUMNS = "id, subject, body, category, status, created_at"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _new_ticket_id() -> str:
    return f"TKT-{uuid.uuid4().hex[:8].upper()}"


def create_ticket(
    *,
    subject: str,
    body: str,
    category: str,
    status: str = "open",
) -> dict:
    """Create a ticket and return the stored row."""
    ticket_id = _new_ticket_id()
    created_at = _now()
    with connect() as conn:
        conn.execute(
            f"INSERT INTO tickets ({_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?)",
            (ticket_id, subject, body, category, status, created_at),
        )
    ticket = get_ticket(ticket_id)
    assert ticket is not None  # just written
    return ticket


def get_ticket(ticket_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS} FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
    return dict(row) if row else None


def list_tickets(limit: int = 50) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM tickets ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


class LocalTicketingClient:
    """In-process ticketing client used by the workflow."""

    def create(self, *, subject: str, body: str, category: str) -> dict:
        return create_ticket(subject=subject, body=body, category=category)

    def get(self, ticket_id: str) -> dict | None:
        return get_ticket(ticket_id)
