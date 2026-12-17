"""FastAPI app: wires state, inference and storage together and streams over SSE."""
from dotenv import load_dotenv

load_dotenv()

import asyncio  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from collections import defaultdict, deque  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from sse_starlette.sse import EventSourceResponse  # noqa: E402

from . import payments, rag, state, storage  # noqa: E402
from .career.graph import INTAKE_QUESTIONS, compile_with_memory  # noqa: E402
from .career.llm import OFFLINE, CoachContext, LLMError, load_models  # noqa: E402
from .inference import llm_mode, stream_answer  # noqa: E402

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app):
    # Bring the search index up to date with knowledge.json. Failure never stops the app:
    # chat still works, just without retrieval.
    try:
        log.info("[rag] index: %s", await asyncio.to_thread(rag.sync_index))
    except Exception as err:  # noqa: BLE001
        log.warning("[rag] index not updated: %s", err)
    yield


app = FastAPI(title="CSE 642 skeleton", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Like FastAPI's 422, but never echoes what was sent (a pasted resume, say)."""
    detail = [{k: v for k, v in e.items() if k not in ("input", "ctx")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "db": storage.db_ok(), "llm": llm_mode(), "payments": payments.status(),
            "rag": rag.status()}


@app.get("/api/payments")
def payments_status() -> dict:
    return payments.status()


class CheckoutRequest(BaseModel):
    offer_id: str


@app.post("/api/checkout")
async def checkout(body: CheckoutRequest, request: Request) -> dict:
    try:
        url = await payments.create_checkout(body.offer_id, request.headers.get("origin", ""))
    except payments.PaymentError as e:
        raise HTTPException(status_code=e.status, detail=e.message) from e
    return {"url": url}


@app.get("/api/chat")
async def chat(session_id: str, prompt: str):
    state.add(session_id, "user", prompt)
    storage.save_message(session_id, "user", prompt)

    async def events():
        # Retrieve: find the site passages closest to the question, and ground the model in them.
        try:
            grounding, hits = await asyncio.to_thread(rag.system_message, prompt)
        except Exception as err:  # noqa: BLE001
            log.warning("[rag] retrieval failed, answering without it: %s", err)
            grounding, hits = None, []
        yield {"event": "sources", "data": json.dumps(
            [{"section": h["section"], "title": h["title"]} for h in hits])}
        messages = ([grounding] if grounding else []) + state.history(session_id)
        answer = ""
        async for piece in stream_answer(messages):
            answer += piece
            yield {"event": "token", "data": piece}
        state.add(session_id, "assistant", answer)
        storage.save_message(session_id, "assistant", answer)
        yield {"event": "done", "data": ""}

    return EventSourceResponse(events())


# --- Career Companion (the S09 LangGraph intake, as a public demo) ---
# Visitors never send a key or pick a model: the server uses its own OpenRouter key
# with one cheap model (COACH_MODEL, else the default in config/models.yaml), or the
# offline model when there is no key. The key goes only into CoachContext.

# One graph for the whole server; InMemorySaver keeps each thread until restart.
coach_graph = compile_with_memory()

# Each visitor's calls spend the site owner's credits, so cap them per visitor.
COACH_LIMIT = int(os.getenv("COACH_LIMIT_PER_HOUR", "30"))
_coach_calls: dict[str, deque] = defaultdict(deque)


def coach_model() -> str:
    """The model the coach uses: offline without a server key, else COACH_MODEL or the default."""
    if not os.getenv("OPENROUTER_API_KEY"):
        return OFFLINE
    return os.getenv("COACH_MODEL") or load_models()["default"]


def _visitor(request: Request) -> str:
    # Through a Cloudflare tunnel every request comes from cloudflared, so prefer its header.
    return request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")


def _allow(visitor: str, now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    calls = _coach_calls[visitor]
    while calls and now - calls[0] > 3600:
        calls.popleft()
    if len(calls) >= COACH_LIMIT:
        return False
    calls.append(now)
    return True


class CoachRequest(BaseModel):
    thread_id: str | None = Field(default=None, max_length=100)
    resume_text: str = Field(default="", max_length=12000)
    answer: str = Field(default="", max_length=500)


@app.get("/api/coach/info")
def coach_info() -> dict:
    model = coach_model()
    return {"model": model, "live": model != OFFLINE, "questions": len(INTAKE_QUESTIONS)}


@app.post("/api/coach")
def coach(req: CoachRequest, request: Request) -> dict:
    if not _allow(_visitor(request)):
        raise HTTPException(429, "That's the limit for this hour. Please try again later.")

    thread_id = req.thread_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}  # never the key

    inputs: dict = {}
    if req.resume_text.strip():
        inputs["resume_text"] = [req.resume_text]
    if req.answer.strip():
        pending = coach_graph.get_state(config).values.get("pending_question")
        label = next((label for label, q in INTAKE_QUESTIONS if q == pending), None)
        if label is None:
            raise HTTPException(400, "No question is waiting for an answer. Start again.")
        inputs["intake_answers"] = [{"label": label, "answer": req.answer.strip()}]

    model = coach_model()
    context = CoachContext(model=model, openrouter_api_key=os.getenv("OPENROUTER_API_KEY", ""))
    try:
        result = coach_graph.invoke(inputs, config, context=context)
    except LLMError as e:
        raise HTTPException(502, str(e)) from None  # LLMError messages never hold the key

    profile = result.get("profile")
    return {
        "thread_id": thread_id,
        "question": None if profile else result.get("pending_question"),
        "step": len([a for a in result.get("intake_answers", []) if a.get("answer")]) + 1,
        "path": result.get("intake_path"),
        "profile": profile or None,
        "errors": result.get("errors", []),
        "model": model,
    }