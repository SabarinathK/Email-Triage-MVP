"""Application configuration.

Environment settings are read from `.env`, and the two pieces of business
configuration that are expected to change per deployment - the tracking-ID
patterns and the customer-facing response templates - live here as plain data.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _drop_blank_env_vars(names: tuple[str, ...] = ("GROQ_BASE_URL",)) -> None:
    """Make a blank env var behave exactly like an unset one.

    `load_dotenv` writes `GROQ_BASE_URL=` into the environment as an empty
    string. ChatGroq reads that variable to build its client, and an empty
    string yields a client with no usable URL - every call then dies with
    httpx.UnsupportedProtocol instead of reaching the API. Popping the blank
    entry lets the SDK fall back to its own default endpoint.
    """
    for name in names:
        if not (os.getenv(name) or "").strip():
            os.environ.pop(name, None)


# Load .env if present. Real values are never logged or echoed back.
load_dotenv(PROJECT_ROOT / ".env")
_drop_blank_env_vars()

PLACEHOLDER_KEY = "replace-me-with-your-groq-api-key"

# --- Classification --------------------------------------------------------

CLASSIFICATION_LABELS = ("tracking", "other")

# Used by the rule-based classifier and as the offline fallback. Keep these
# lowercase; matching is done against lowercased email text.
TRACKING_KEYWORDS = (
    "tracking",
    "track & trace",
    "track and trace",
    "shipment",
    "consignment",
    "parcel",
    "package",
    "delivery",
    "deliver",
    "courier",
    "waybill",
    "awb",
    "dispatch",
    "shipped",
    "in transit",
    "out for delivery",
    "where is my order",
)

# --- Tracking ID recognition ----------------------------------------------
# Ordered most-specific-first. Add or tune patterns here to match your carriers.
TRACKING_ID_PATTERNS: tuple[tuple[str, str], ...] = (
    ("ups", r"\b1Z[0-9A-Z]{16}\b"),
    ("usps_intl", r"\b[A-Z]{2}\d{9}US\b"),
    ("usps", r"\b9[0-9]{21}\b"),
    ("dhl", r"\bJJD\d{18}\b"),
    ("generic_trk", r"\bTRK-?\d{6,}\b"),
    ("fedex_12", r"\b\d{12}\b"),
    ("fedex_15", r"\b\d{15}\b"),
)

# Fallback: pick up an ID that follows an explicit label, e.g. "Tracking #: ABC123XYZ".
TRACKING_ID_LABEL_PATTERN = (
    r"tracking\s*(?:number|numbers|id|no\.?|#|code)\s*[:#]?\s*([A-Za-z0-9\-]{6,})"
)

# --- Response templates ---------------------------------------------------
# Rendered with str.format(). Keep the placeholders in sync with graph.py.
RESPONSE_TEMPLATES = {
    "tracking_found": (
        "Hi,\n\n"
        "Thanks for getting in touch. Here is the latest information on your shipment:\n\n"
        "  Tracking ID        : {tracking_id}\n"
        "  Carrier            : {carrier}\n"
        "  Status             : {status}\n"
        "  Last update        : {last_update}\n"
        "  Estimated delivery : {eta}\n\n"
        "You can check this again at any time using the tracking ID above.\n\n"
        "Best regards,\n"
        "Customer Support"
    ),
    "no_tracking_found": (
        "Hi,\n\n"
        "Thanks for contacting us. We were not able to match your message to a "
        "shipment in our system.\n\n"
        "We have logged this for our team (ticket {ticket_id}) and someone will "
        "contact you shortly to help track it down.\n\n"
        "Best regards,\n"
        "Customer Support"
    ),
    "other": (
        "Hi,\n\n"
        "Thanks for your message. We have created a ticket for you "
        "(reference {ticket_id}) and a member of our team will contact you shortly.\n\n"
        "Best regards,\n"
        "Customer Support"
    ),
}


@dataclass
class Settings:
    """Mutable at runtime so tests can point at a temporary database."""

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_temperature: float = 0.0
    groq_base_url: str = ""
    database_path: str = "./data/app.db"
    classifier_mode: str = "auto"

    @property
    def has_groq_key(self) -> bool:
        key = (self.groq_api_key or "").strip()
        return bool(key) and key != PLACEHOLDER_KEY

    @property
    def db_file(self) -> Path:
        path = Path(self.database_path)
        return path if path.is_absolute() else PROJECT_ROOT / path


def _as_float(raw: str, default: float) -> float:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def load_settings() -> Settings:
    return Settings(
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        groq_temperature=_as_float(os.getenv("GROQ_TEMPERATURE", "0"), 0.0),
        groq_base_url=os.getenv("GROQ_BASE_URL", "").strip(),
        database_path=os.getenv("DATABASE_PATH", "./data/app.db"),
        classifier_mode=os.getenv("CLASSIFIER_MODE", "auto"),
    )


settings = load_settings()
