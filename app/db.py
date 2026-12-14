"""SQLite access helpers.

Each call to `connect()` opens its own short-lived connection. That keeps the
app safe when FastAPI runs sync endpoints across its worker threads, which is
also why the connection is never cached on the module.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking_records (
    tracking_id  TEXT PRIMARY KEY,
    carrier      TEXT NOT NULL,
    status       TEXT NOT NULL,
    last_update  TEXT NOT NULL,
    eta          TEXT,
    recipient    TEXT,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    id          TEXT PRIMARY KEY,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    category    TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickets_created_at ON tickets (created_at DESC);
"""


@contextmanager
def connect(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a connection to the app database, committing on clean exit."""
    path = Path(db_path) if db_path is not None else settings.db_file
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Create tables if they do not exist. Safe to call on every startup."""
    with connect(db_path) as conn:
        conn.executescript(SCHEMA)
