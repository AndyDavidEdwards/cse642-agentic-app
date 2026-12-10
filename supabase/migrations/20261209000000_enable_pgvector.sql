-- pgvector: lets Postgres store embeddings (lists of numbers that capture meaning) and find
-- the closest matches. Needed for the retrieval step of RAG. Creates no tables by itself.
-- The Docker stack already enables it in docker/db-init; this keeps local Supabase the same.
create extension if not exists vector;
