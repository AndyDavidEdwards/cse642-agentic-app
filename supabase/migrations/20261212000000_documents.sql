-- RAG: passages of the public website and their embeddings (BAAI/bge-small-en-v1.5, 384 numbers).
-- Filled by the backend from backend/app/knowledge.json (see backend/app/rag.py). The backend also
-- creates this table itself if it's missing, so this file mainly keeps hosted Supabase in step.
create extension if not exists vector;

create table if not exists public.documents (
  id text primary key,
  section text not null,
  title text not null,
  content text not null,
  content_hash text not null,
  embedding vector(384) not null
);

create index if not exists documents_embedding_idx
  on public.documents using hnsw (embedding vector_cosine_ops);
