# /build-feature

Implement a planned feature end-to-end following Devtalk AI conventions.

## When to use

After `/plan-feature` has been approved. You should have a written plan (scope, components, API, data model, test plan) before running this command.

## What to provide

Either reference the plan from the current conversation, or paste the key sections inline.

Example invocations:
```
/build-feature [implement the plan above]
/build-feature Add the streaming message endpoint from the plan — backend only, skip frontend for now.
```

---

## Instructions

### 1. Pre-implementation checklist

Before writing the first line of code:
- Confirm the plan is approved and scope is clear.
- Read all files that will be modified (never edit a file you haven't read).
- Identify which skills apply and read them: `.claude/skills/`.
- Check `CLAUDE.md` quality and security rules.

### 2. Implementation order

Follow this order to avoid broken intermediate states:

1. **Database / migrations** — schema changes, RLS policies, seed data if needed.
2. **Backend models** — Pydantic models and DB row types first.
3. **Backend services** — business logic, no routes yet.
4. **Backend routes** — wire routes to services; add auth dependency.
5. **Backend tests** — write and run integration tests before moving to frontend.
6. **Frontend types** — shared TypeScript types matching backend response shapes.
7. **Frontend API client** — typed wrappers in `lib/api.ts`.
8. **Frontend hooks** — data-fetching and state hooks.
9. **Frontend components** — UI components consuming hooks.
10. **Frontend route / page** — wire components into a page.
11. **E2E test** — Playwright test covering the happy path.

Skip steps that don't apply (e.g., backend-only feature skips 6–11).

### 3. Per-file rules

**Backend (Python)**
- All route handlers are thin: validate input → call service → return response.
- Services contain all business logic; they never import FastAPI types.
- Use `async def` for all route handlers and DB calls.
- Every new route needs the `current_user: User = Depends(get_current_user)` dependency.
- Never bypass RLS by using the service role key in user-facing code paths.
- Never log request bodies that may contain secrets or PII.

**Frontend (TypeScript/Next.js)**
- Default to Server Components. Add `"use client"` only for interactivity or browser APIs.
- All API calls go through `lib/api.ts` — no raw `fetch` in components.
- Streaming responses use `ReadableStream` in `lib/hooks/useStream.ts`.
- No `any` types. Define interfaces in `types/index.ts`.
- Handle loading, error, and empty states in every data-dependent component.

**LangGraph / AI**
- Follow `.claude/skills/langgraph-agent/SKILL.md` for graph structure.
- Nodes must be pure functions with typed `state` input and output.
- All graph runs must emit a LangSmith trace (ensure `LANGCHAIN_TRACING_V2=true` in env).

### 4. Quality gates — run before declaring done

```bash
# Backend
cd backend
ruff check .
mypy app/
pytest -v

# Frontend
cd frontend
npm run lint
npm run type-check
npm run build   # catches runtime import errors
```

All must pass with zero errors before reporting the feature complete.

### 5. Security checklist before finishing

- [ ] No secrets or keys hardcoded anywhere
- [ ] All new routes have `get_current_user` dependency
- [ ] New tables have RLS policies
- [ ] No service-role key used in user-facing code paths
- [ ] User-supplied IDs are validated against JWT claims
- [ ] File uploads validated for MIME type and size (if applicable)
- [ ] No sensitive data logged

### 6. Report completion

Summarise:
- Files created / modified (with line counts)
- Tests added and passing
- Any deferred items or follow-up tickets needed
- How to manually verify the feature (step-by-step)