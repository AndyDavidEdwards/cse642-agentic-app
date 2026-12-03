"""Shared test setup. Every test runs offline: real HTTP requests fail the test."""
from pathlib import Path

import httpx
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a network call was attempted")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture
def resume_text() -> str:
    return (FIXTURES / "resume_label_value.txt").read_text(encoding="utf-8")


@pytest.fixture
def resume_answers(resume_text) -> dict[str, str]:
    """The fixture resume as {label: value}, for answering the interview."""
    answers = {}
    for line in resume_text.splitlines():
        label, sep, value = line.partition(":")
        if sep:
            answers[label.strip()] = value.strip()
    return answers
