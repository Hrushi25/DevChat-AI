# Roadmap

Status legend: ✅ Done · 🚧 In progress · 📋 Planned · 💡 Idea

---

## Phase 1 — MVP (Current)

Goal: end-to-end working chat with auth, streaming, and persistence.

| Feature | Status | Notes |
|---------|--------|-------|
| Monorepo scaffolding | ✅ | Frontend, backend, docs, infra, scripts |
| Supabase Auth (email/password) | 📋 | Login, signup, session refresh |
| Chat session CRUD | 📋 | Create, list, rename, delete chats |
| Send message + stream response | 📋 | SSE from FastAPI, token-by-token render |
| Persist chat history | 📋 | `messages` table, RLS enforced |
| LangGraph agent (single node) | 📋 | History-aware, single LLM call |
| LangSmith tracing | 📋 | Trace every run, tag by user/session |
| Basic CI | 📋 | Lint + type-check on PR |

---

## Phase 2 — Polish & DX

Goal: production-ready UX and developer experience.

| Feature | Status | Notes |
|---------|--------|-------|
| Markdown rendering in chat | 📋 | Code blocks, syntax highlight |
| Chat title auto-generation | 📋 | LLM-generated from first message |
| Keyboard shortcuts | 📋 | Submit, new chat, focus input |
| Error handling & retry | 📋 | Stream error recovery, toast notifications |
| Loading / skeleton states | 📋 | |
| Mobile-responsive layout | 📋 | |
| Docker Compose dev setup | 📋 | Single command local start |
| End-to-end tests (Playwright) | 📋 | Auth, send message, stream |

---

## Phase 3 — Context & Intelligence

Goal: make the assistant genuinely useful for coding tasks.

| Feature | Status | Notes |
|---------|--------|-------|
| File upload (code context) | 💡 | Attach files to a message |
| Codebase indexing | 💡 | Vector search over repo files |
| Multi-turn memory | 💡 | Summarise long histories |
| Model selection | 💡 | Switch between Claude / GPT-4o |
| System prompt customisation | 💡 | Per-chat persona / instructions |
| Token usage display | 💡 | Show cost per message |

---

## Phase 4 — Collaboration & Scale

Goal: team features and production hardening.

| Feature | Status | Notes |
|---------|--------|-------|
| Shared chat threads | 💡 | Invite collaborators |
| Org / workspace model | 💡 | Multi-tenant RLS |
| API key management | 💡 | Bring-your-own key |
| Rate limiting | 💡 | Per-user, per-minute caps |
| Audit logging | 💡 | Who sent what, when |
| Usage analytics dashboard | 💡 | LangSmith + custom metrics |
| Self-hosted deployment guide | 💡 | Fly.io / Railway / AWS |

---

## Known Risks & Open Questions

- **Streaming reliability** — SSE over serverless functions (Vercel) has max duration limits; may need a dedicated streaming server or edge runtime.
- **LangGraph state persistence** — for long conversations, checkpointing strategy needs to be defined (Supabase vs Redis).
- **Cost control** — no hard spending caps on LLM API keys for MVP; Phase 2 must add rate limiting.
- **RLS correctness** — critical to audit all Supabase policies before opening to real users.
