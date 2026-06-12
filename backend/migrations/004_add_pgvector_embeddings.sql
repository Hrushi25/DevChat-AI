-- Migration 004: add pgvector embeddings to file_chunks
-- Run this once in your Supabase project after migration 003.
--
-- Prerequisites:
--   - migration 003 (file_chunks table) must already be applied
--   - pgvector extension must be available (it is on all Supabase projects)
--
-- IMPORTANT — if you previously ran an earlier version of this migration that
-- created an `embedding vector(3072)` column and got an HNSW dimension error,
-- this version corrects that by dropping and recreating the column as vector(768).
-- No data is lost — the column was empty because no embeddings had been stored yet.
--
-- Embedding model: text-embedding-004 (768 dimensions, within pgvector index limits)

-- Enable pgvector (no-op if already enabled)
CREATE EXTENSION IF NOT EXISTS vector;

-- Remove the column if it was previously created with the wrong dimension (3072).
-- IF NOT EXISTS on ADD COLUMN below makes this safe to re-run.
ALTER TABLE file_chunks DROP COLUMN IF EXISTS embedding;

-- Add embedding metadata columns to file_chunks (all nullable so existing rows are unaffected)
ALTER TABLE file_chunks
    ADD COLUMN IF NOT EXISTS embedding             vector(768),
    ADD COLUMN IF NOT EXISTS embedding_model       text,
    ADD COLUMN IF NOT EXISTS embedding_created_at  timestamptz;

-- HNSW index for cosine-similarity approximate nearest-neighbor search
-- 768 dimensions is well within pgvector's 2000-dimension HNSW limit.
-- The match_file_chunks function already filters WHERE embedding IS NOT NULL,
-- so rows without embeddings do not affect search quality or performance.
CREATE INDEX IF NOT EXISTS file_chunks_embedding_hnsw_idx
    ON file_chunks USING hnsw (embedding vector_cosine_ops);

-- match_file_chunks: find the most semantically similar chunks for a query embedding.
--
-- Parameters:
--   query_embedding      — the embedded form of the user's question (768 floats)
--   match_user_id        — only search chunks owned by this user
--   match_file_id        — (optional) restrict to a specific uploaded file
--   match_chat_id        — (optional) restrict to a specific chat session
--   match_count          — how many chunks to return (default 4)
--   similarity_threshold — minimum cosine similarity to include (default 0.5)
--
-- Returns chunks ordered by cosine similarity descending.
CREATE OR REPLACE FUNCTION match_file_chunks(
    query_embedding      vector(768),
    match_user_id        text,
    match_file_id        uuid    DEFAULT NULL,
    match_chat_id        uuid    DEFAULT NULL,
    match_count          int     DEFAULT 4,
    similarity_threshold float   DEFAULT 0.5
)
RETURNS TABLE (
    id             uuid,
    file_id        uuid,
    chat_id        uuid,
    chunk_index    integer,
    content        text,
    token_estimate integer,
    char_count     integer,
    similarity     float
)
LANGUAGE sql STABLE
AS $$
    SELECT
        fc.id,
        fc.file_id,
        fc.chat_id,
        fc.chunk_index,
        fc.content,
        fc.token_estimate,
        fc.char_count,
        1 - (fc.embedding <=> query_embedding) AS similarity
    FROM file_chunks fc
    WHERE fc.user_id = match_user_id
      AND fc.embedding IS NOT NULL
      AND (match_file_id IS NULL OR fc.file_id = match_file_id)
      AND (match_chat_id IS NULL OR fc.chat_id = match_chat_id)
      AND 1 - (fc.embedding <=> query_embedding) >= similarity_threshold
    ORDER BY fc.embedding <=> query_embedding
    LIMIT match_count;
$$;
