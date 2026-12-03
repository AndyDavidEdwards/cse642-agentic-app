"""Tests for the Career Companion API in app/main.py.

Offline: the offline model needs no key, and every OpenRouter reply here is
faked by replacing httpx's transport, so no test touches the network.
"""
import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.career.graph import INTAKE_QUESTIONS
from app.career.llm import OPENROUTER_KEY_URL, OPENROUTER_URL, load_models

FAKE_KEY = "sk-or-v1-api-test-canary-9876543210"
CHEAP = "google/gemini-3.5-flash-lite"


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


# --- GET /api/models ---


def test_models_returns_models_yaml(client):
    response = client.get("/api/models")
    assert response.status_code == 200
    assert response.json() == load_models()


# --- POST /api/coach, offline ---


def test_interview_over_the_api(client, resume_text):
    first = client.post("/api/coach", json={"model": "offline"}).json()
    thread = first["thread_id"]
    assert first["question"] == INTAKE_QUESTIONS[0][1]
    assert first["profile"] is None
    assert first["path"] is None  # no path until the profile is extracted

    body = first
    for answer in answers_from(resume_text):
        body = client.post(
            "/api/coach", json={"thread_id": thread, "model": "offline", "answer": answer}
        ).json()

    assert body["thread_id"] == thread
    assert body["question"] is None
    assert body["path"] == "conversation"
    assert body["profile"]["name"] == "Jamie Rivers"
    assert body["errors"] == []
    assert set(body) == {"thread_id", "question", "path", "profile", "errors"}


def test_resume_over_the_api(client, resume_text):
    body = client.post("/api/coach", json={"model": "offline", "resume_text": resume_text}).json()
    assert body["profile"]["years_experience"] == 6
    assert body["question"] is None
    assert body["path"] == "resume"


@pytest.mark.parametrize("model", ["not a model id", "no-slash", "a/b c", "../etc/passwd"])
def test_malformed_model_is_refused(client, model):
    response = client.post("/api/coach", json={"model": model})
    assert response.status_code == 400


def test_custom_model_id_is_accepted(client, openrouter):
    body = client.post("/api/coach", json={"model": "mistralai/mistral-small:free"}).json()
    assert body["question"] == INTAKE_QUESTIONS[0][1]  # asking needs no model call
    assert openrouter.requests == []


def test_answer_with_no_pending_question_is_refused(client):
    response = client.post(
        "/api/coach", json={"thread_id": "fresh-thread", "model": "offline", "answer": "Ada"}
    )
    assert response.status_code == 400


def test_real_model_without_a_key_fails_cleanly(client, openrouter, resume_text):
    response = client.post("/api/coach", json={"model": CHEAP, "resume_text": resume_text})
    assert response.status_code == 502
    assert "No OpenRouter key" in response.json()["detail"]
    assert openrouter.requests == []  # failed before any network call


def test_real_model_gets_the_key_from_context(client, openrouter, resume_text):
    profile = {
        "name": "Jamie Rivers",
        "current_role": "Data Analyst",
        "years_experience": 6,
        "skills": [{"name": "Python", "level": "advanced"}],
        "interests": ["Mentoring"],
        "target_role": "ML Engineer",
    }
    openrouter.reply = lambda request: httpx.Response(
        200, json={"choices": [{"message": {"content": json.dumps(profile)}}]}
    )

    response = client.post(
        "/api/coach", json={"model": CHEAP, "api_key": FAKE_KEY, "resume_text": resume_text}
    )

    assert response.status_code == 200
    assert response.json()["profile"]["skills"] == [{"name": "python", "level": "advanced"}]
    [request] = openrouter.requests
    assert str(request.url) == OPENROUTER_URL
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"


# --- the key is never logged, returned or saved ---


def test_key_is_never_returned_logged_or_checkpointed(client, logs, capsys, resume_text):
    seen = []
    first = client.post("/api/coach", json={"model": "offline", "api_key": FAKE_KEY})
    seen.append(first.text)
    thread = first.json()["thread_id"]
    for answer in answers_from(resume_text):
        seen.append(
            client.post(
                "/api/coach",
                json={"thread_id": thread, "model": "offline", "api_key": FAKE_KEY, "answer": answer},
            ).text
        )

    # Error responses too: a bad model, and a body FastAPI cannot parse.
    seen.append(client.post("/api/coach", json={"model": "no pe", "api_key": FAKE_KEY}).text)
    bad = client.post("/api/coach", json=[{"api_key": FAKE_KEY}])
    assert bad.status_code == 422
    seen.append(bad.text)
    seen.append(client.post("/api/coach", json={"api_key": FAKE_KEY, "answer": 123}).text)

    out = capsys.readouterr()
    assert "sk-or-" not in "".join(seen)
    assert "sk-or-" not in logs.text + out.out + out.err

    saver = main.coach_graph.checkpointer
    saved = repr((list(saver.list({"configurable": {"thread_id": thread}})), dict(saver.storage)))
    assert "sk-or-" not in saved


# --- POST /api/coach/test-key ---


def test_good_key_uses_the_key_endpoint_only(client, openrouter, logs):
    openrouter.reply = lambda request: httpx.Response(
        200,
        json={"data": {"label": "sk-or-v1-api...210", "limit": 10, "limit_remaining": 9.5,
                       "usage": 0.5, "is_free_tier": False}},
    )

    response = client.post("/api/coach/test-key", json={"api_key": FAKE_KEY})

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["limit_remaining"] == 9.5
    assert "label" not in body
    assert "sk-or-" not in response.text + logs.text
    [request] = openrouter.requests  # exactly one call, and not to a model
    assert request.method == "GET"
    assert str(request.url) == OPENROUTER_KEY_URL
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"


def test_rejected_key(client, openrouter):
    openrouter.reply = lambda request: httpx.Response(401, json={"error": {"message": "User not found."}})
    body = client.post("/api/coach/test-key", json={"api_key": FAKE_KEY}).json()
    assert body["ok"] is False
    assert "sk-or-" not in json.dumps(body)


def test_empty_key_makes_no_call(client, openrouter):
    body = client.post("/api/coach/test-key", json={}).json()
    assert body["ok"] is False
    assert openrouter.requests == []


def test_openrouter_down_gives_502_without_the_key(client, openrouter):
    def down(request):
        raise httpx.ConnectError("connection refused", request=request)

    openrouter.reply = down
    response = client.post("/api/coach/test-key", json={"api_key": FAKE_KEY})
    assert response.status_code == 502
    assert "sk-or-" not in response.text
