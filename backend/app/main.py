"""FastAPI app: wires state, inference and storage together and streams over SSE."""
from dotenv import load_dotenv

load_dotenv()

import asyncio  # noqa: E402
import json  # noqa: E402
import logging  # noqa: E402
from contextlib import asynccontextmanager  # noqa: E402

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from sse_starlette.sse import EventSourceResponse  # noqa: E402

from . import payments, rag, state, storage  # noqa: E402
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
