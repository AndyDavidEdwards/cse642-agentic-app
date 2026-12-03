"""Tests for app/career/llm.py and config/models.yaml. Offline: no key, no network."""
import json

import httpx
import pytest

from app.career.llm import (
    OFFLINE,
    OPENROUTER_URL,
    CoachContext,
    LLMError,
    complete_json,
    default_model,
    load_models,
    offline_json,
)

FAKE_KEY = "sk-or-v1-test-not-a-real-key"


def reply_with(content: str, seen: list | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.MockTransport(handler)


# --- config/models.yaml ---


def test_models_yaml_has_offline_and_five_tiers():
    config = load_models()
    ids = [m["id"] for m in config["models"]]
    assert OFFLINE in ids
    assert config["default"] in ids
    assert [m["tier"] for m in config["models"]] == ["offline", "free", "cheap", "mid", "high"]
    for m in config["models"]:
        assert set(m) == {"id", "label", "tier"}


def test_default_model_is_the_cheap_one():
    tiers = {m["id"]: m["tier"] for m in load_models()["models"]}
    assert tiers[default_model()] == "cheap"


# --- CoachContext ---


def test_repr_hides_the_key():
    ctx = CoachContext(model="google/gemini-3.5-flash-lite", openrouter_api_key=FAKE_KEY)
    assert FAKE_KEY not in repr(ctx)
    assert FAKE_KEY not in str(ctx)
    assert "***" in repr(ctx)


def test_repr_without_a_key():
    assert repr(CoachContext(model=OFFLINE)) == "CoachContext(model='offline', openrouter_api_key='')"


# --- offline model ---


def test_offline_reads_label_value_lines(no_network):
    text = "Name: Ada Lovelace\nCurrent role: Data analyst\nsome other line\nYears-experience: 7\n"
    assert complete_json(CoachContext(model=OFFLINE), "Extract a profile.", text) == {
        "name": "Ada Lovelace",
        "current_role": "Data analyst",
        "years_experience": "7",
    }


def test_offline_keeps_colons_in_values_and_last_repeat(no_network):
    assert offline_json("Link: https://example.com\nName: A\nName: B") == {
        "link": "https://example.com",
        "name": "B",
    }


def test_offline_with_no_labels_returns_empty(no_network):
    assert complete_json(CoachContext(model=OFFLINE), "x", "just a sentence") == {}


# --- OpenRouter path, with a fake transport ---


def test_no_key_fails_before_any_network(no_network):
    with pytest.raises(LLMError, match="No OpenRouter key"):
        complete_json(CoachContext(model="google/gemini-3.5-flash-lite"), "x", "y")


def test_sends_json_request_and_parses_reply():
    seen = []
    ctx = CoachContext(model="google/gemini-3.5-flash-lite", openrouter_api_key=FAKE_KEY)
    result = complete_json(ctx, "Be brief.", "Hi", transport=reply_with('{"ok": true}', seen))

    assert result == {"ok": True}
    request = seen[0]
    assert str(request.url) == OPENROUTER_URL
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "google/gemini-3.5-flash-lite"
    assert body["response_format"] == {"type": "json_object"}
    assert FAKE_KEY not in request.content.decode()  # the key goes only in the header


@pytest.mark.parametrize(
    "content",
    ['```json\n{"ok": true}\n```', 'Sure! {"ok": true} Hope that helps.'],
)
def test_parses_fenced_or_wrapped_json(content):
    ctx = CoachContext(model="m", openrouter_api_key=FAKE_KEY)
    assert complete_json(ctx, "x", "y", transport=reply_with(content)) == {"ok": True}


@pytest.mark.parametrize("content", ["not json", "[1, 2]"])
def test_rejects_a_reply_that_is_not_an_object(content):
    ctx = CoachContext(model="m", openrouter_api_key=FAKE_KEY)
    with pytest.raises(LLMError, match="JSON object"):
        complete_json(ctx, "x", "y", transport=reply_with(content))


def test_http_error_message_never_contains_the_key():
    transport = httpx.MockTransport(lambda request: httpx.Response(401, json={"error": "bad key"}))
    ctx = CoachContext(model="m", openrouter_api_key=FAKE_KEY)
    with pytest.raises(LLMError) as info:
        complete_json(ctx, "x", "y", transport=transport)
    assert "401" in str(info.value)
    assert FAKE_KEY not in str(info.value)
    assert info.value.__cause__ is None
