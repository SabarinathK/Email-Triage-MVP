"""Tracking-ID extraction and normalisation."""

from __future__ import annotations

import pytest

from app.tracking_id import extract_tracking_id, normalize_tracking_id


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Where is my parcel? TRK123456", "TRK123456"),
        ("my tracking id is trk-123456 thanks", "TRK123456"),
        ("Ref 1Z999AA10123456784 please", "1Z999AA10123456784"),
        ("USPS 9400111899223197428490", "9400111899223197428490"),
        ("tracking number: ABC123XYZ", "ABC123XYZ"),
    ],
)
def test_extracts_known_formats(text, expected):
    assert extract_tracking_id(text) == expected


def test_normalisation_is_case_and_separator_insensitive():
    assert normalize_tracking_id("trk-123 456") == "TRK123456"
    assert normalize_tracking_id("TRK123456") == "TRK123456"


@pytest.mark.parametrize(
    "text",
    [
        "I would like a refund please.",
        "Can you tell me about your pricing?",
        "short 12345",
    ],
)
def test_returns_none_when_no_id_present(text):
    assert extract_tracking_id(text) is None


def test_empty_text_is_safe():
    assert extract_tracking_id("") is None
