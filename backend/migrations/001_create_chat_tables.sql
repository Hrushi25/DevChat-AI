-- Migration 001: create chats and messages tables
-- Run this once in your Supabase project via the SQL editor.

CREATE TABLE IF NOT EXISTS chats (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    text        NOT NULL,
    title      text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    chat_id        uuid        NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role           text        NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content        text        NOT NULL,
    provider       text,
    model          text,
    input_tokens   integer     NOT NULL DEFAULT 0,
    output_tokens  integer     NOT NULL DEFAULT 0,
    total_tokens   integer     NOT NULL DEFAULT 0,
    estimated_cost numeric     NOT NULL DEFAULT 0,
    created_at     timestamptz NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX IF NOT EXISTS chats_user_id_created_at_idx
    ON chats (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS messages_chat_id_created_at_idx
    ON messages (chat_id, created_at ASC);
