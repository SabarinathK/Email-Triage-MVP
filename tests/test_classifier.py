"""Classifier behaviour: parsing, rules, the Groq path, and the fallback."""

from __future__ import annotations

import pytest

from app.classifier import (
    FallbackClassifier,
    GroqClassifier,
    RuleClassifier,
    parse_label,
)
from tests.helpers import ExplodingChat, FakeChat


# --- response parsing ------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("tracking", "tracking"), ("OTHER", "other"), ("  Tracking.\n", "tracking"), ("other.", "other")],
)
def test_parse_label_accepts_expected_shapes(raw, expected):
    assert parse_label(raw) == expected


@pytest.mark.parametrize("raw", ["banana", "", None, "I am not sure"])
def test_parse_label_rejects_unexpected_output(raw):
    with pytest.raises(ValueError):
        parse_label(raw)


# --- rule classifier ------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Where is my package?",
        "My parcel has not arrived.",
        "Please check shipment 1Z999AA10123456784",
        "Any update on delivery?",
    ],
)
def test_rules_classify_tracking_emails(text):
    result = RuleClassifier().classify(text)
    assert result.label == "tracking"
    assert result.source == "rules"


@pytest.mark.parametrize(
    "text",
    ["I want a refund for my invoice.", "Do you offer gift wrapping?"],
)
def test_rules_classify_non_tracking_emails(text):
    assert RuleClassifier().classify(text).label == "other"


# --- Groq classifier ------------------------------------------------------


def test_groq_classifier_uses_injected_chat():
    result = GroqClassifier(chat=FakeChat("tracking")).classify("hello")
    assert result.label == "tracking"
    assert result.source == "groq"


def test_groq_classifier_raises_on_unusable_response():
    with pytest.raises(ValueError):
        GroqClassifier(chat=FakeChat("no idea")).classify("hello")


# --- fallback -------------------------------------------------------------


def test_fallback_uses_rules_when_primary_fails():
    classifier = FallbackClassifier(GroqClassifier(chat=ExplodingChat()), RuleClassifier())
    result = classifier.classify("Where is my parcel?")
    assert result.label == "tracking"
    assert "fallback" in result.source


def test_fallback_still_reaches_other_when_primary_fails():
    classifier = FallbackClassifier(GroqClassifier(chat=ExplodingChat()), RuleClassifier())
    assert classifier.classify("I would like a refund.").label == "other"
