# Devtalk AI — Claude Code Project Instructions

## Project Overview

Devtalk AI is a production-grade AI coding and document assistant. Users can log in, select a model, chat with AI, upload documents, connect GitHub context, generate artifacts, run agent workflows, and track usage via observability tooling.

## Repository Layout

```
devtalk-ai/
├── frontend/          # Next.js 14, TypeScript, Tailwind, shadcn/ui
├── backend/           # FastAPI, Python 3.11+, LangChain, LangGraph
├── docs/              # Architecture, roadmap, API docs
├── infra/             # Docker, CI/CD, cloud deployment configs
├── scripts/           # Developer utilities
├── .claude/
│   ├── commands/      # Custom slash commands (see below)
│   └── skills/        # Domain knowledge guides
├── CLAUDE.md          # ← you are here
├── .env.example       # All required env vars (no secrets)
└── .gitignore
```

## Custom Commands

Use these slash commands during development:

| Command | When to use |
|---------|-------------|
| `/plan-feature` | Design a new feature before writing code |
| `/build-feature` | Implement a planned feature end-to-end |
| `/review-code` | Review a diff or file for correctness and quality |
| `/write-tests` | Generate tests for existing or new code |
| `/debug-error` | Diagnose and fix a bug or error |
| `/update-docs` | Keep docs in sync after a code change |
| `/security-review` | Audit a change for security issues |

Full command definitions live in `.claude/commands/`.

## Skills Reference

Consult these before implementing in a given domain:

| Skill | Path |
|-------|------|
| Next.js frontend patterns | `.claude/skills/frontend-nextjs/SKILL.md` |
| FastAPI backend patterns | `.claude/skills/backend-fastapi/SKILL.md` |
| LangGraph agent design | `.claude/skills/langgraph-agent/SKILL.md` |
| Supabase DB + RLS | `.claude/skills/supabase-db/SKILL.md` |
| RAG pipeline | `.claude/skills/rag-pipeline/SKILL.md` |
| LangSmith evaluation | `.claude/skills/langsmith-eval/SKILL.md` |
| Claude Code workflow | `.claude/skills/claude-code-workflow/SKILL.md` |

---

## Code Quality Rules

### General
- TypeScript strict mode must pass with zero errors (`tsc --noEmit`).
- Python must pass `ruff check` (linting) and `mypy` (type checking) with no errors.
- All public functions must have type signatures; no `any` in TypeScript, no untyped dicts in Python.
- No dead code, commented-out blocks, or TODOs left in committed code — use GitHub issues instead.
- Maximum function length: 40 lines. Extract helpers if exceeded.
- Default to no comments. Add one only when the WHY is non-obvious.

### Frontend
- `npm run lint` and `npm run type-check` must pass before every commit.
- No inline styles. Use Tailwind utility classes only.
- shadcn/ui components must not be edited manually — use the CLI to add/update.
- All data-fetching components handle loading, error, and empty states.
- No secrets or API keys in frontend code or Next.js public env vars (`NEXT_PUBLIC_*`).

### Backend
- `ruff check . && mypy app/` must pass before every commit.
- All routes have Pydantic request/response models — no raw dicts in route signatures.
- All database access goes through the service layer, never directly from routes.
- All endpoints are covered by at least one integration test.

### Tests
- Frontend: Vitest for unit tests, Playwright for E2E.
- Backend: pytest with real Supabase (no mocking the database — see security rules).
- Test files mirror source structure: `src/foo.ts` → `tests/foo.test.ts`.
- New features require tests before the PR is mergeable.

---

## Security Rules

### Secrets
- **Never** hardcode secrets, API keys, or passwords anywhere in the codebase.
- **Never** log or print secret values, even in debug output.
- **Never** commit `.env` files. Only `.env.example` (with placeholder values) is committed.
- All secrets come from environment variables loaded via `pydantic-settings` (backend) or `process.env` (frontend server-side only).
- `SUPABASE_SERVICE_ROLE_KEY` is backend-only. It must never appear in any frontend file or `NEXT_PUBLIC_*` variable.

### Authentication
- All backend API endpoints require a valid Supabase JWT in the `Authorization: Bearer` header.
- JWT validation happens in the `get_current_user` FastAPI dependency — it must be applied to every router.
- Never trust user-supplied IDs without verifying they match the authenticated user's JWT claims.

### Supabase Row-Level Security
- Every table that stores user data **must** have RLS enabled and enforced policies.
- Policies must be audited before any table is opened to real users.
- Service-role bypasses RLS — only use it for background jobs and migrations, never for user-facing queries.
- New migrations must include corresponding RLS policy updates.

### API Security
- Rate limiting must be applied to all LLM-calling endpoints (Phase 2+).
- API keys returned in responses must be redacted (show only last 4 chars).
- CORS must explicitly allowlist origins — never use `*` in production.
- File uploads must validate MIME type and size server-side, not just client-side.

### Dependency Security
- Run `npm audit` (frontend) and `pip-audit` (backend) in CI.
- Do not add dependencies with known high/critical CVEs without documented justification.

---

## Git & PR Conventions

- Branch naming: `feat/<short-name>`, `fix/<short-name>`, `chore/<short-name>`
- Commit messages: imperative mood, present tense (`add streaming endpoint`, not `added`)
- PRs require: description of change, test plan, and screenshots for UI changes
- No force-pushing to `main`
- CI must pass before merge (lint, type-check, tests)

---

## Environment Variables

All variables are documented in `.env.example`. Key categories:

- `NEXT_PUBLIC_SUPABASE_*` — browser-safe Supabase config
- `SUPABASE_SERVICE_ROLE_KEY` — backend only, never expose
- `SUPABASE_JWT_SECRET` — backend only, for JWT validation
- `ANTHROPIC_API_KEY` — backend only
- `LANGCHAIN_*` — LangSmith tracing config
- `NEXT_PUBLIC_API_URL` — backend URL, safe for browser

---

## Architecture Reference

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system diagram, data model, and key design decisions.