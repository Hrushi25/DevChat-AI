-- Migration 005: add source metadata columns to uploaded_files
-- Run this after migration 004 (or 003 if not using vector RAG).
--
-- These columns record where a file came from.
--   source='upload'  — regular file upload (default for existing rows)
--   source='github'  — imported from a GitHub repository
--
-- All new columns are nullable so existing rows are unaffected when the
-- migration runs. The source column gets DEFAULT 'upload' so rows inserted
-- without an explicit value are labelled correctly.
--
-- Migration 005 is required before using GitHub import with persistence.
-- Regular file upload and chat work without this migration.

ALTER TABLE uploaded_files
    ADD COLUMN IF NOT EXISTS source         text DEFAULT 'upload',
    ADD COLUMN IF NOT EXISTS source_owner   text,
    ADD COLUMN IF NOT EXISTS source_repo    text,
    ADD COLUMN IF NOT EXISTS source_branch  text,
    ADD COLUMN IF NOT EXISTS source_path    text,
    ADD COLUMN IF NOT EXISTS source_url     text;

-- Useful for looking up all GitHub files from a specific repo later.
CREATE INDEX IF NOT EXISTS uploaded_files_source_idx
    ON uploaded_files(source, source_owner, source_repo);
