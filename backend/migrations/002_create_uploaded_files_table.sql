-- Migration 002: create uploaded_files table
-- Run this once in your Supabase project via the SQL editor after migration 001.

CREATE TABLE IF NOT EXISTS uploaded_files (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      text        NOT NULL,
    chat_id      uuid        REFERENCES chats(id) ON DELETE SET NULL,
    filename     text        NOT NULL,
    content_type text,
    size_bytes   integer     NOT NULL,
    line_count   integer     NOT NULL DEFAULT 0,
    char_count   integer     NOT NULL DEFAULT 0,
    content      text        NOT NULL,
    preview      text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX IF NOT EXISTS uploaded_files_user_id_created_at_idx
    ON uploaded_files (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS uploaded_files_chat_id_created_at_idx
    ON uploaded_files (chat_id, created_at DESC);
