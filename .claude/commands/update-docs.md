# /update-docs

Keep documentation in sync after a code change.

## When to use

- After adding, removing, or changing a backend API endpoint
- After changing the data model (tables, columns, RLS policies)
- After a significant frontend architectural change (new route, new hook pattern)
- After changing environment variables
- After completing a roadmap milestone
- When docs are out of date with the current code

## What to provide

Describe what changed:
```
/update-docs Added POST /api/chats/{id}/messages streaming endpoint
/update-docs Renamed SUPABASE_KEY to SUPABASE_ANON_KEY in env config
/update-docs Completed Phase 1 MVP — update roadmap statuses
/update-docs [no args] — audit all docs against current code
```

---

## Instructions

### 1. Audit current state

Before making changes, read the following files:
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `README.md`
- `frontend/README.md`
- `backend/README.md`
- `.env.example`
- `CLAUDE.md`

Then read the relevant source files to understand what has actually changed.

### 2. Identify gaps

For each doc file, check:

**README.md**
- Does the quick-start still work? (dependencies, commands)
- Is the tech stack table accurate?
- Are the documentation links still valid?

**docs/ARCHITECTURE.md**
- Does the system diagram reflect current components?
- Is the data model table accurate (all tables, columns, FK relationships)?
- Are the API endpoint tables complete?
- Are the design decisions still accurate?
- Is the frontend/backend directory structure current?

**docs/ROADMAP.md**
- Are completed features marked ✅?
- Are in-progress features marked 🚧?
- Are newly discovered risks or questions listed?
- Should any items move between phases?

**frontend/README.md**
- Is the directory structure accurate?
- Are env var names and descriptions correct?
- Are npm scripts accurate?

**backend/README.md**
- Is the directory structure accurate?
- Is the API reference table complete and accurate?
- Are env var names and descriptions correct?
- Is the LangGraph agent description accurate?

**.env.example**
- Are all required env vars present with placeholder values?
- Are env vars that no longer exist removed?
- Are new env vars annotated with a clear description?

**CLAUDE.md**
- Do the skills and commands lists match actual files in `.claude/`?
- Are any new quality or security rules needed based on recent learnings?

### 3. Update rules

- Change only what is factually incorrect or missing — do not rewrite docs that are still accurate.
- Keep descriptions concise. Docs should tell the reader what they need to know, not narrate every decision.
- Preserve existing formatting conventions (table format, heading levels, emoji status icons).
- Do not add `TODO` markers in docs — record open questions in `docs/ROADMAP.md` under "Open Questions".
- Never include actual secrets or environment variable values in docs.

### 4. Report

List every file modified with a one-line summary of what changed:
```
docs/ARCHITECTURE.md — added messages table columns, updated API endpoint table
.env.example         — renamed SUPABASE_KEY → SUPABASE_ANON_KEY, added LLM_MODEL
docs/ROADMAP.md      — marked auth and chat CRUD as ✅ complete
```

If any docs are too far out of date to fix incrementally, flag them with:
> WARNING: `<file>` requires a significant rewrite — recommend a dedicated `/plan-feature update-docs` session.