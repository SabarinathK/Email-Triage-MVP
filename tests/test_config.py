"""Configuration handling, including the blank-base-URL regression."""

from __future__ import annotations

import os

from app.classifier import build_chat_model
from app.config import _drop_blank_env_vars, settings


def _resolved_base_url(chat) -> str:
    """Reach the URL the Groq SDK actually built its client with."""
    client = getattr(getattr(chat, "client", None), "_client", None)
    return str(getattr(client, "base_url", ""))


def test_drop_blank_env_vars_removes_empty_values(monkeypatch):
    monkeypatch.setenv("GROQ_BASE_URL", "")
    _drop_blank_env_vars()
    assert "GROQ_BASE_URL" not in os.environ


def test_drop_blank_env_vars_removes_whitespace_only_values(monkeypatch):
    monkeypatch.setenv("GROQ_BASE_URL", "   ")
    _drop_blank_env_vars()
    assert "GROQ_BASE_URL" not in os.environ


def test_drop_blank_env_vars_keeps_a_real_value(monkeypatch):
    monkeypatch.setenv("GROQ_BASE_URL", "https://api.x.ai/v1")
    _drop_blank_env_vars()
    assert os.environ["GROQ_BASE_URL"] == "https://api.x.ai/v1"


def test_blank_base_url_would_break_the_client_and_the_fix_restores_it(monkeypatch):
    """Regression: a blank `GROQ_BASE_URL=` line in .env produced a client with
    no usable URL, so every Groq call failed with httpx.UnsupportedProtocol
    before it ever reached the network.
    """
    monkeypatch.setattr(settings, "groq_api_key", "test-key-not-used")
    monkeypatch.setattr(settings, "groq_base_url", "")

    # Simulate the poisoned environment that load_dotenv creates.
    monkeypatch.setenv("GROQ_BASE_URL", "")
    assert _resolved_base_url(build_chat_model()) == "", "expected the bug to reproduce"

    # The sanitiser is the fix.
    _drop_blank_env_vars()
    assert _resolved_base_url(build_chat_model()).startswith("http")


def test_blank_base_url_setting_is_not_forwarded_to_the_client(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key-not-used")
    monkeypatch.setattr(settings, "groq_base_url", "")
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    assert _resolved_base_url(build_chat_model()).startswith("http")


def test_explicit_base_url_override_is_used(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "test-key-not-used")
    monkeypatch.setattr(settings, "groq_base_url", "https://api.x.ai/v1")
    monkeypatch.delenv("GROQ_BASE_URL", raising=False)
    assert "x.ai" in _resolved_base_url(build_chat_model())
