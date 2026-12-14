"""Extract and normalise tracking IDs from free-form email text."""

from __future__ import annotations

import re

from .config import TRACKING_ID_LABEL_PATTERN, TRACKING_ID_PATTERNS

_COMPILED = tuple(
    (name, re.compile(pattern, re.IGNORECASE)) for name, pattern in TRACKING_ID_PATTERNS
)
_LABELED = re.compile(TRACKING_ID_LABEL_PATTERN, re.IGNORECASE)


def normalize_tracking_id(raw: str) -> str:
    """Uppercase and strip spaces/hyphens.

    Customers write `trk-123456`, `TRK 123456`, and `TRK123456` for the same
    shipment, so lookups use one canonical form.
    """
    return re.sub(r"[\s\-]+", "", raw).upper()


def extract_tracking_id(text: str) -> str | None:
    """Return the first tracking ID found, or None.

    Carrier-specific patterns are tried first (they are the most reliable),
    then an explicitly labelled ID such as `Tracking #: ABC123XYZ`.
    """
    for _name, pattern in _COMPILED:
        match = pattern.search(text)
        if match:
            return normalize_tracking_id(match.group(0))

    match = _LABELED.search(text)
    if match:
        return normalize_tracking_id(match.group(1))

    return None
