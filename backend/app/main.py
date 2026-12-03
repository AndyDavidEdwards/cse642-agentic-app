"""FastAPI app: wires state, inference and storage together and streams over SSE."""
from dotenv import load_dotenv

load_dotenv()

import re  # noqa: E402
import uuid  # noqa: E402

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from pydantic import BaseModel, Field, SecretStr  # noqa: E402
from sse_starlette.sse import EventSourceResponse  # noqa: E402

from . import state, storage  # noqa: E402
from .career.graph import INTAKE_QUESTIONS, compile_with_memory  # noqa: E402
from .career.llm import CoachContext, LLMError, check_key, load_models  # noqa: E402
from .inference import llm_mode, stream_answer  # noqa: E402

app = FastAPI(title="CSE 642 skeleton")

# One graph for the whole server; InMemorySaver keeps each thread until restart.
coach_graph = compile_with_memory()


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Like FastAPI's 422, but never echoes what was sent: it could hold a key."""
    detail = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "db": storage.db_ok(), "llm": llm_mode()}


@app.get("/api/chat")
async def chat(session_id: str, prompt: str):
    state.add(session_id, "user", prompt)
    storage.save_message(session_id, "user", prompt)

    async def events():
        answer = ""
        async for piece in stream_answer(state.history(session_id)):
            answer += piece
            yield {"event": "token", "data": piece}
        state.add(session_id, "assistant", answer)
        storage.save_message(session_id, "assistant", answer)
        yield {"event": "done", "data": ""}

    return EventSourceResponse(events())


# --- Career Companion ---
# The key arrives per request, goes only into CoachContext (runtime context),
# and is never logged, returned, or put in State or config["configurable"].


# A custom OpenRouter model id typed into the page, e.g. "mistralai/mistral-small:free".
CUSTOM_MODEL_ID = re.compile(r"[a-z0-9][a-z0-9._-]*/[A-Za-z0-9._:-]{1,100}")


class CoachRequest(BaseModel):
    thread_id: str | None = Field(default=None, max_length=100)
    model: str | None = None  # an id from config/models.yaml; empty = the default
    api_key: SecretStr = SecretStr("")
    resume_text: str = ""
    answer: str = ""


class KeyRequest(BaseModel):
    api_key: SecretStr = SecretStr("")


@app.get("/api/models")
def models() -> dict:
    return load_models()


@app.post("/api/coach")
def coach(req: CoachRequest) -> dict:
    config_models = load_models()
    model = (req.model or "").strip() or config_models["default"]
    listed = {m["id"] for m in config_models["models"]}
    if model not in listed and not CUSTOM_MODEL_ID.fullmatch(model):
        raise HTTPException(
            400, "Model must be one from GET /api/models or an OpenRouter id like vendor/model."
        )

    thread_id = req.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}  # never the key

    inputs: dict = {}
    if req.resume_text.strip():
        inputs["resume_text"] = [req.resume_text]
    if req.answer.strip():
        pending = coach_graph.get_state(config).values.get("pending_question")
        label = next((label for label, q in INTAKE_QUESTIONS if q == pending), None)
        if label is None:
            raise HTTPException(400, "No question is waiting for an answer in this thread.")
        inputs["intake_answers"] = [{"label": label, "answer": req.answer.strip()}]

    context = CoachContext(model=model, openrouter_api_key=req.api_key.get_secret_value())
    try:
        result = coach_graph.invoke(inputs, config, context=context)
    except LLMError as e:
        raise HTTPException(502, str(e)) from None  # LLMError messages never hold the key

    profile = result.get("profile")
    return {
        "thread_id": thread_id,
        "question": None if profile else result.get("pending_question"),
        "path": result.get("intake_path"),
        "profile": profile or None,
        "errors": result.get("errors", []),
    }


@app.post("/api/coach/test-key")
def coach_test_key(req: KeyRequest) -> dict:
    try:
        return check_key(req.api_key.get_secret_value())
    except LLMError as e:
        raise HTTPException(502, str(e)) from None
