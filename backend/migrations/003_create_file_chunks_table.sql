-- Migration 003: create file_chunks table
-- Run this once in your Supabase project via the SQL editor after migration 002.

CREATE TABLE IF NOT EXISTS file_chunks (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    file_id        uuid        NOT NULL REFERENCES uploaded_files(id) ON DELETE CASCADE,
    user_id        text        NOT NULL,
    chat_id        uuid        REFERENCES chats(id) ON DELETE SET NULL,
    chunk_index    integer     NOT NULL,
    content        text        NOT NULL,
    token_estimate integer     NOT NULL DEFAULT 0,
    char_count     integer     NOT NULL DEFAULT 0,
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- Look up all chunks for a file in order
CREATE INDEX IF NOT EXISTS file_chunks_file_id_chunk_index_idx
    ON file_chunks (file_id, chunk_index);

-- Look up chunks by user (for ownership checks)
CREATE INDEX IF NOT EXISTS file_chunks_user_id_created_at_idx
    ON file_chunks (user_id, created_at DESC);

-- Look up chunks belonging to a chat session
CREATE INDEX IF NOT EXISTS file_chunks_chat_id_created_at_idx
    ON file_chunks (chat_id, created_at DESC);
