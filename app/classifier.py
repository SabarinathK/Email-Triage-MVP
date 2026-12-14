"""Email classification.

`GroqClassifier` is the primary path (ChatGroq). `RuleClassifier` is both the
offline mode and the safety net: if the model call fails for any reason the
workflow still produces an answer instead of returning a 500.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from .config import CLASSIFICATION_LABELS, TRACKING_KEYWORDS, settings
from .tracking_id import extract_tracking_id

logger = logging.getLogger(__name__)

Classification = Literal["tracking", "other"]

SYSTEM_PROMPT = (
    "You are an email triage assistant for a logistics customer-support inbox.\n"
    "Classify each customer email into exactly one category.\n\n"
    "tracking: the customer is asking about the status, location, or delivery of a "
    "shipment, order, parcel, or package, or has referenced a tracking number.\n"
    "other: everything else - billing, returns, refunds, product questions, "
    "complaints, spam, or anything you are unsure about.\n\n"
    "Reply with exactly one word: either tracking or other. "
    "No punctuation, no explanation."
)


@dataclass(frozen=True)
class ClassificationResult:
    """Returned instead of a bare label so callers know which path produced it."""

    label: Classification
    source: str


class Classifier(Protocol):
    def classify(self, text: str) -> ClassificationResult: ...


def parse_label(raw: Any) -> Classification:
    """Pull a label out of a model response.

    Strict on purpose: only the first word is considered, so an unexpected or
    chatty response raises and the caller can fall back to rules rather than
    silently guessing.
    """
    tokens = re.findall(r"[a-z]+", str(raw or "").lower())
    if tokens and tokens[0] in CLASSIFICATION_LABELS:
        return tokens[0]  # type: ignore[return-value]
    raise ValueError(f"Unrecognised classification response: {raw!r}")


class RuleClassifier:
    """Keyword + tracking-ID heuristic. No network, fully deterministic."""

    source = "rules"

    def classify(self, text: str) -> ClassificationResult:
        lowered = text.lower()
        if any(keyword in lowered for keyword in TRACKING_KEYWORDS):
            return ClassificationResult("tracking", self.source)
        # A well-formed tracking ID is strong evidence on its own.
        if extract_tracking_id(text):
            return ClassificationResult("tracking", self.source)
        return ClassificationResult("other", self.source)


def build_chat_model() -> Any:
    """Construct the ChatGroq client from settings.

    Imports are local so that importing this module never requires a key.
    """
    from langchain_groq import ChatGroq

    if not settings.has_groq_key:
        raise RuntimeError("GROQ_API_KEY is not configured")

    kwargs: dict[str, Any] = {
        "model": settings.groq_model,
        "api_key": settings.groq_api_key,
        "temperature": settings.groq_temperature,
    }
    if settings.groq_base_url:
        kwargs["base_url"] = settings.groq_base_url
    return ChatGroq(**kwargs)


class GroqClassifier:
    """Primary classifier. `chat` is injectable so tests never hit the network."""

    source = "groq"

    def __init__(self, chat: Any | None = None) -> None:
        self._chat = chat

    @property
    def chat(self) -> Any:
        if self._chat is None:
            self._chat = build_chat_model()
        return self._chat

    def classify(self, text: str) -> ClassificationResult:
        from langchain_core.messages import HumanMessage, SystemMessage

        response = self.chat.invoke(
            [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=text)]
        )
        return ClassificationResult(parse_label(getattr(response, "content", response)), self.source)


class FallbackClassifier:
    """Try the primary classifier; on any failure use the fallback."""

    def __init__(self, primary: Classifier, fallback: Classifier) -> None:
        self._primary = primary
        self._fallback = fallback

    def classify(self, text: str) -> ClassificationResult:
        try:
            return self._primary.classify(text)
        except Exception as exc:  # noqa: BLE001 - any failure must degrade, not 500
            logger.warning("Primary classifier failed (%s: %s); using rules", type(exc).__name__, exc)
            result = self._fallback.classify(text)
            return ClassificationResult(result.label, f"{result.source} (fallback)")


def build_default_classifier() -> Classifier:
    """Pick a classifier from configuration.

    CLASSIFIER_MODE: `auto` (Groq when a key is present) | `groq` | `rules`.
    """
    rules = RuleClassifier()
    mode = (settings.classifier_mode or "auto").strip().lower()

    if mode == "rules":
        return rules
    if mode == "groq":
        return FallbackClassifier(GroqClassifier(), rules)
    if settings.has_groq_key:
        return FallbackClassifier(GroqClassifier(), rules)

    logger.warning("GROQ_API_KEY not set; using the rule-based classifier")
    return rules
