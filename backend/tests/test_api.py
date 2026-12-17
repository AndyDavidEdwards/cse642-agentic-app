"""Tests for the site's Career Companion API in app/main.py.

On the public site the visitor never sends a key or picks a model: the server
uses its own OPENROUTER_API_KEY with one cheap model, or the offline model when
it has no key. Every OpenRouter reply here is faked, so no test touches the network.
"""
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.career.graph import INTAKE_QUESTIONS
from app.career.llm import OPENROUTER_URL, load_models

FAKE_KEY = "sk-or-v1-api-test-canary-9876543210"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """No server key or model override unless a test sets one; a fresh rate limit."""
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("COACH_MODEL", raising=False)
    main._coach_calls.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def openrouter(monkeypatch):
    """Fake OpenRouter: set .reply to a function(request) -> httpx.Response."""

    class Fake:
        requests: list[httpx.Request] = []
        reply = staticmethod(lambda request: httpx.Response(500))

    def handle(transport, request):
        Fake.requests.append(request)
        return Fake.reply(request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    Fake.requests = []
    return Fake


@pytest.fixture
def logs(caplog):
    caplog.set_level(logging.DEBUG)
    return caplog


def answers_from(resume_text: str) -> list[str]:
    values = dict(line.split(":", 1) for line in resume_text.splitlines() if ":" in line)
    return [values[label].strip() for label, _ in INTAKE_QUESTIONS]


PROFILE = {
    "name": "Jamie Rivers",
    "current_role": "Data Analyst",
    "years_experience": 6,
    "skills": [{"name": "Python", "level": "advanced"}],
    "interests": ["Mentoring"],
    "target_role": "ML Engineer",
}


# --- which model the coach uses ---


def test_without_a_server_key_the_coach_is_offline(client):
    assert client.get("/api/coach/info").json() == {
        "model": "offline", "live": False, "questions": len(INTAKE_QUESTIONS)
    }


def test_with_a_server_key_it_uses_the_default_cheap_model(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    info = client.get("/api/coach/info")
    assert info.json()["model"] == load_models()["default"]
    assert info.json()["live"] is True
    assert "sk-or-" not in info.text


def test_coach_model_can_be_overridden(client, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    monkeypatch.setenv("COACH_MODEL", "openai/gpt-4o-mini")
    assert client.get("/api/coach/info").json()["model"] == "openai/gpt-4o-mini"


def test_a_model_or_key_sent_by_the_visitor_is_ignored(client, openrouter, resume_text):
    body = client.post(
        "/api/coach",
        json={"model": "anthropic/claude-opus-5.5", "api_key": FAKE_KEY, "resume_text": resume_text},
    ).json()
    assert body["model"] == "offline"  # no server key, so offline whatever was sent
    assert openrouter.requests == []


# --- POST /api/coach, offline ---


def test_interview_over_the_api(client, resume_text):
    first = client.post("/api/coach", json={}).json()
    thread = first["thread_id"]
    assert first["question"] == INTAKE_QUESTIONS[0][1]
    assert first["step"] == 1
    assert first["profile"] is None

    body = first
    for answer in answers_from(resume_text):
        body = client.post("/api/coach", json={"thread_id": thread, "answer": answer}).json()

    assert body["thread_id"] == thread
    assert body["question"] is None
    assert body["path"] == "conversation"
    assert body["profile"]["name"] == "Jamie Rivers"
    assert body["errors"] == []


def test_resume_over_the_api(client, resume_text):
    body = client.post("/api/coach", json={"resume_text": resume_text}).json()
    assert body["profile"]["years_experience"] == 6
    assert body["question"] is None
    assert body["path"] == "resume"


def test_answer_with_no_pending_question_is_refused(client):
    response = client.post("/api/coach", json={"thread_id": "fresh-thread", "answer": "Ada"})
    assert response.status_code == 400


def test_oversized_resume_is_refused_without_echoing_it(client):
    response = client.post("/api/coach", json={"resume_text": "secret-resume " * 1000})
    assert response.status_code == 422
    assert "secret-resume" not in response.text


# --- live model, server key ---


def test_live_model_uses_the_server_key(client, openrouter, monkeypatch, resume_text):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    openrouter.reply = lambda request: httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(PROFILE)}}]}
    )

    response = client.post("/api/coach", json={"resume_text": resume_text})

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["skills"] == [{"name": "python", "level": "advanced"}]
    assert body["model"] == load_models()["default"]
    assert "sk-or-" not in response.text
    [request] = openrouter.requests
    assert str(request.url) == OPENROUTER_URL
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    assert json.loads(request.content)["model"] == load_models()["default"]


def test_openrouter_down_gives_502_without_the_key(client, openrouter, monkeypatch, resume_text):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)

    def down(request):
        raise httpx.ConnectError("connection refused", request=request)

    openrouter.reply = down
    response = client.post("/api/coach", json={"resume_text": resume_text})
    assert response.status_code == 502
    assert "sk-or-" not in response.text


def test_key_is_never_returned_logged_or_checkpointed(
    client, openrouter, monkeypatch, logs, capsys, resume_text
):
    monkeypatch.setenv("OPENROUTER_API_KEY", FAKE_KEY)
    openrouter.reply = lambda request: httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(PROFILE)}}]}
    )
    seen = []
    first = client.post("/api/coach", json={})
    seen.append(first.text)
    thread = first.json()["thread_id"]
    for answer in answers_from(resume_text):
        seen.append(client.post("/api/coach", json={"thread_id": thread, "answer": answer}).text)
    seen.append(client.post("/api/coach", json=[{"answer": 1}]).text)

    out = capsys.readouterr()
    assert "sk-or-" not in "".join(seen)
    assert "sk-or-" not in logs.text + out.out + out.err
    saver = main.coach_graph.checkpointer
    saved = repr((list(saver.list({"configurable": {"thread_id": thread}})), dict(saver.storage)))
    assert "sk-or-" not in saved


# --- rate limit ---


def test_each_visitor_is_capped_per_hour(client, monkeypatch):
    monkeypatch.setattr(main, "COACH_LIMIT", 3)
    me = {"cf-connecting-ip": "203.0.113.7"}
    codes = [client.post("/api/coach", json={}, headers=me).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    other = client.post("/api/coach", json={}, headers={"cf-connecting-ip": "198.51.100.2"})
    assert other.status_code == 200


def test_the_cap_resets_after_an_hour(monkeypatch):
    monkeypatch.setattr(main, "COACH_LIMIT", 1)
    assert main._allow("v", now=0.0) is True
    assert main._allow("v", now=10.0) is False
    assert main._allow("v", now=3601.0) is True
