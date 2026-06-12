-- Migration 006: additional indexes for GitHub import queries
-- Run this after migration 005 (which created the source columns).
-- Safe to re-run: all statements use IF NOT EXISTS.

-- Index for finding all GitHub-imported files in a specific chat session.
-- Used by list_github_files_for_chat() and the github_repo_summary LangGraph tool.
CREATE INDEX IF NOT EXISTS uploaded_files_chat_source_idx
    ON uploaded_files(chat_id, source)
    WHERE source IS NOT NULL;
