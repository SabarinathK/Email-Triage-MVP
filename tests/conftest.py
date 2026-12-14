"""Shared fixtures.

Every test runs against its own temporary SQLite file, and the graph is always
built with an injected classifier so the suite never needs a network connection
or an API key.
"""

from __future__ import annotations

import pytest

from app import tracking_service
from app.config import settings
from app.db import init_db
from tests.helpers import graph_for


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the app at a fresh database for the duration of one test."""
    db_file = tmp_path / "test.db"
    monkeypatch.setattr(settings, "database_path", str(db_file))
    init_db()
    return db_file


@pytest.fixture
def seeded_db(temp_db):
    """A temp database that already contains the sample tracking records."""
    tracking_service.seed_records()
    return temp_db


@pytest.fixture
def client(seeded_db):
    """FastAPI test client wired to a static classifier."""
    from fastapi.testclient import TestClient

    from app import graph as graph_module
    from app.main import app

    graph_module.set_graph(graph_for("tracking"))
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        graph_module.reset_graph()
