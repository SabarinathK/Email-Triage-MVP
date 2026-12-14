"""Test doubles shared across the suite."""

from __future__ import annotations

from types import SimpleNamespace

from app.classifier import Classification, ClassificationResult
from app.graph import build_graph


class StaticClassifier:
    """Always returns a fixed label, so graph routing is deterministic."""

    def __init__(self, label: Classification = "tracking") -> None:
        self.label = label

    def classify(self, text: str) -> ClassificationResult:
        return ClassificationResult(self.label, "static-test")


class FakeChat:
    """Minimal stand-in for a LangChain chat model."""

    def __init__(self, content: str) -> None:
        self.content = content

    def invoke(self, messages):  # noqa: ANN001 - matches BaseChatModel.invoke
        return SimpleNamespace(content=self.content)


class ExplodingChat:
    """Raises on invoke, to exercise the classifier fallback path."""

    def invoke(self, messages):  # noqa: ANN001
        raise RuntimeError("simulated provider outage")


def graph_for(label: Classification):
    """Build the real compiled graph with a fixed classification."""
    return build_graph(classifier=StaticClassifier(label))
