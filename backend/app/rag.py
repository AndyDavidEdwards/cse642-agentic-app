"""Retrieval layer (RAG): finds the passages of the public site that best match a question.

- Passages come from knowledge.json, which scripts/sync_landing.py builds from the public
  landing page and public/writing.md (published posts) in the career wiki. Only what is
  already public is searchable.
- Embeddings come from a small free model that runs inside the backend (fastembed with
  BAAI/bge-small-en-v1.5, 384 numbers per passage). No API key, no per-use cost.
- Vectors live in Postgres with pgvector, in the public.documents table.

Run `python -m app.rag --check` inside the backend container to rebuild the index and print
what a few sample questions retrieve.
"""
import hashlib
import json
import logging
import os
import sys
from functools import lru_cache
from pathlib import Path

import psycopg

from .storage import DB_URL

log = logging.getLogger("uvicorn.error")

KNOWLEDGE_FILE = Path(__file__).with_name("knowledge.json")
MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
TOP_K = 5
MAX_DISTANCE = 0.55   # cosine distance; passages further than this are treated as not relevant

SCHEMA = f"""
create extension if not exists vector;
create table if not exists public.documents (
  id text primary key,
  section text not null,
  title text not null,
  content text not null,
  content_hash text not null,
  embedding vector({DIMENSIONS}) not null
);
create index if not exists documents_embedding_idx
  on public.documents using hnsw (embedding vector_cosine_ops);
"""


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding  # imported lazily: loading the model takes a second or two
    return TextEmbedding(MODEL_NAME, cache_dir=os.getenv("FASTEMBED_CACHE", "/opt/models"))


def _vec(values) -> str:
    return "[" + ",".join(f"{float(v):.6f}" for v in values) + "]"


def _passages() -> list[dict]:
    try:
        return json.loads(KNOWLEDGE_FILE.read_text(encoding="utf-8"))["passages"]
    except FileNotFoundError:
        return []


def sync_index() -> dict:
    """Make public.documents match knowledge.json: embed new or changed passages, drop removed ones."""
    passages = _passages()
    with psycopg.connect(DB_URL, connect_timeout=3) as conn:
        conn.execute(SCHEMA)
        existing = dict(conn.execute("select id, content_hash from public.documents").fetchall())
        wanted = {p["id"]: p for p in passages}
        todo = [p for p in passages
                if existing.get(p["id"]) != hashlib.sha256(p["text"].encode()).hexdigest()]
        if todo:
            vectors = list(_model().passage_embed([p["text"] for p in todo]))
            for p, v in zip(todo, vectors):
                conn.execute(
                    """insert into public.documents (id, section, title, content, content_hash, embedding)
                       values (%s, %s, %s, %s, %s, %s::vector)
                       on conflict (id) do update set section = excluded.section, title = excluded.title,
                         content = excluded.content, content_hash = excluded.content_hash,
                         embedding = excluded.embedding""",
                    (p["id"], p["section"], p["title"], p["text"],
                     hashlib.sha256(p["text"].encode()).hexdigest(), _vec(v)),
                )
        removed = [i for i in existing if i not in wanted]
        if removed:
            conn.execute("delete from public.documents where id = any(%s)", (removed,))
        total = conn.execute("select count(*) from public.documents").fetchone()[0]
    return {"passages": total, "embedded": len(todo), "removed": len(removed)}


def search(question: str, k: int = TOP_K) -> list[dict]:
    """Return up to k passages closest in meaning to the question (closest first)."""
    vector = _vec(next(iter(_model().query_embed([question]))))
    with psycopg.connect(DB_URL, connect_timeout=3) as conn:
        rows = conn.execute(
            """select section, title, content, embedding <=> %s::vector as distance
               from public.documents order by distance limit %s""",
            (vector, k),
        ).fetchall()
    return [{"section": s, "title": t, "text": c, "distance": round(float(d), 3)}
            for s, t, c, d in rows if d <= MAX_DISTANCE]


def status() -> dict:
    try:
        with psycopg.connect(DB_URL, connect_timeout=2) as conn:
            n = conn.execute("select count(*) from public.documents").fetchone()[0]
        return {"passages": n}
    except psycopg.Error:
        return {"passages": 0}


SYSTEM_PROMPT = """You are the assistant on Andy Edwards' website (The Fusion Cell).
Answer questions about Andy, his services, his approach, how to work with him, and his
published writing and research, using ONLY the facts in the passages below. When an answer
comes from one of his posts, give the post's link. Keep answers short and plain: two to five
sentences, in a warm, direct voice. Refer to Andy in the third person.

Rules:
- If the passages don't contain the answer, say you don't know that from the site, and
  suggest booking the free 30-minute discovery call.
- Never invent clients, numbers, prices, dates or credentials that aren't in the passages.
- Don't share or guess anything private (salary, current clients, personal contact details).
- When you mention booking the discovery call, give this exact link: {booking}
  Never write a placeholder such as "[booking link]".

Passages from the website and Andy's posts:
{passages}"""


def booking_link() -> str:
    """The discovery-call link from the site's Contact passage (the first booking link on the page)."""
    import re
    for p in _passages():
        if p["section"] == "Contact":
            m = re.search(r"https://calendly\.com/\S+?(?=[;\s]|$)", p["text"])
            if m:
                return m.group(0)
    return "the booking button on the site"


def system_message(question: str) -> tuple[dict, list[dict]]:
    """Build the grounding message for the model, and return the passages it used."""
    hits = search(question)
    if hits:
        text = "\n\n".join(f"[{h['section']} · {h['title']}]\n{h['text']}" for h in hits)
    else:
        text = "(No passage on the site matches this question.)"
    return {"role": "system", "content": SYSTEM_PROMPT.format(passages=text, booking=booking_link())}, hits


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("index:", sync_index())
        for q in ["What does Andy offer?", "How much is a strategy session?",
                  "How do I book a call?", "Has he worked in banking?", "What is Andy's salary?",
                  "What is UL 4600?", "Can you certify a neural network for safety?"]:
            hits = search(q)
            print(f"\nQ: {q}")
            for h in hits:
                print(f"   {h['distance']:.3f}  [{h['section']}] {h['title']}")
            if not hits:
                print("   (nothing relevant)")
