-- Migration 007: rate limiting and usage tracking tables
-- Run this after 006_add_github_import_metadata_indexes.sql

-- Usage log: one row per LLM call.
CREATE TABLE IF NOT EXISTS usage_logs (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         text        NOT NULL,
    chat_id         uuid        NULL,
    message_id      uuid        NULL,
    provider        text,
    model           text,
    route           text,
    input_tokens    integer     DEFAULT 0,
    output_tokens   integer     DEFAULT 0,
    total_tokens    integer     DEFAULT 0,
    estimated_cost  numeric     DEFAULT 0,
    rag_used        boolean     DEFAULT false,
    rag_mode        text,
    tool_count      integer     DEFAULT 0,
    duration_ms     integer,
    created_at      timestamptz DEFAULT now()
);

-- Rate limit events: one row per action that counts toward a limit.
CREATE TABLE IF NOT EXISTS rate_limit_events (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id      text        NOT NULL,
    limit_type   text        NOT NULL,
    route        text,
    count_value  integer     DEFAULT 1,
    cost_value   numeric     DEFAULT 0,
    window_start timestamptz NOT NULL,
    window_end   timestamptz NOT NULL,
    created_at   timestamptz DEFAULT now()
);

-- Indexes
CREATE INDEX IF NOT EXISTS usage_logs_user_created_idx
    ON usage_logs(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS usage_logs_chat_created_idx
    ON usage_logs(chat_id, created_at DESC)
    WHERE chat_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS rate_limit_events_user_type_window_idx
    ON rate_limit_events(user_id, limit_type, window_start, window_end);
