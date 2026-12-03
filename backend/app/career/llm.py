"""Model access for the Career Companion graph.

The model id and the OpenRouter key travel in CoachContext, the graph's
runtime context (context_schema=CoachContext, read with runtime.context).
Never put the key in State or in config["configurable"]: the checkpointer
saves both.

The "offline" model needs no key and makes no network call: it reads
"Label: value" lines from the prompt. Tests use it.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import yaml

OFFLINE = "offline"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_FILE = Path(__file__).resolve().parents[2] / "config" / "models.yaml"


class LLMError(RuntimeError):
    """A model call failed. The message never contains the key."""


@dataclass(frozen=True)
class CoachContext:
    model: str
    openrouter_api_key: str = field(default="")

    def __repr__(self) -> str:
        hidden = "***" if self.openrouter_api_key else ""
        return f"CoachContext(model={self.model!r}, openrouter_api_key={hidden!r})"


def load_models(path: Path = MODELS_FILE) -> dict:
    """Read config/models.yaml: {"default": id, "models": [{id, label, tier}, ...]}."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def default_model(path: Path = MODELS_FILE) -> str:
    return load_models(path)["default"]


def complete_json(
    ctx: CoachContext,
    system: str,
    user: str,
    *,
    timeout: float = 60.0,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Ask the model for exactly one JSON object and return it as a dict.

    `transport` is only for tests (httpx.MockTransport), so they need no network.
    """
    if ctx.model == OFFLINE:
        return offline_json(user)
    if not ctx.openrouter_api_key:
        raise LLMError(f"No OpenRouter key was given for model {ctx.model!r}.")

    payload = {
        "model": ctx.model,
        "messages": [
            {"role": "system", "content": system + "\nReply with one JSON object only."},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {ctx.openrouter_api_key}"}
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(OPENROUTER_URL, json=payload, headers=headers)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
    except httpx.HTTPStatusError as e:
        raise LLMError(f"OpenRouter returned HTTP {e.response.status_code}.") from None
    except httpx.HTTPError as e:
        raise LLMError(f"Could not reach OpenRouter ({type(e).__name__}).") from None
    except (KeyError, IndexError, TypeError, ValueError):
        raise LLMError("OpenRouter sent a reply with no message in it.") from None
    return _parse_object(content)


def offline_json(text: str) -> dict:
    """The offline model: turn "Label: value" lines into {"label": "value"}.

    Labels are lowercased, with spaces and dashes turned into underscores, so
    "Current role: Analyst" becomes {"current_role": "Analyst"}. Other lines
    are ignored; a repeated label keeps its last value.
    """
    result = {}
    for line in text.splitlines():
        match = re.match(r"^\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:\s*(.*?)\s*$", line)
        if match:
            label = re.sub(r"[\s-]+", "_", match.group(1).lower())
            result[label] = match.group(2)
    return result


def _parse_object(content: str) -> dict:
    text = content.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    try:
        value = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        try:
            value = json.loads(text[start : end + 1]) if 0 <= start < end else None
        except ValueError:
            value = None
    if not isinstance(value, dict):
        raise LLMError("The model did not reply with a JSON object.")
    return value
