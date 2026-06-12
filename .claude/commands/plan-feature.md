# /plan-feature

Plan a new feature for Devtalk AI before writing any code.

## When to use

Run this before starting any non-trivial feature. It produces a written plan you review and approve — no code is written until you confirm.

## What to provide

Describe the feature in natural language. Include:
- What the user can do (user-facing behaviour)
- Which part of the stack is affected (frontend / backend / both / infra)
- Any known constraints (deadline, performance requirement, must-not-break list)

Example invocation:
```
/plan-feature Add document upload: users can upload a PDF, it gets chunked and embedded, and they can ask questions about it in the chat.
```

---

## Instructions

When this command is invoked, do the following — in order — before writing any code:

### 1. Read context
- Read `CLAUDE.md` for project rules and conventions.
- Read `docs/ARCHITECTURE.md` for the current system design.
- Read `docs/ROADMAP.md` to check whether this feature is already planned and at what phase.
- Identify which skill files are relevant and read them (`.claude/skills/`).

### 2. Clarify (if needed)
If the request is ambiguous, ask at most 2 clarifying questions before proceeding. Do not ask obvious questions.

### 3. Produce a written plan with these sections:

**Summary** — one paragraph describing the feature and why it matters.

**User story** — "As a [user], I can [action] so that [outcome]."

**Scope** — bullet list of what IS in scope and what is NOT (be explicit about what is deferred).

**Affected components** — list each file or module that will be created or changed, with a one-line description of the change.

**Data model changes** — any new tables, columns, or indexes; include proposed RLS policies.

**API changes** — new or modified endpoints with method, path, request shape, response shape.

**Frontend changes** — new routes, components, or hooks; note any new shadcn/ui components needed.

**AI/agent changes** — if this touches LangGraph, describe the graph change (new nodes, edges, state fields).

**Security considerations** — auth requirements, RLS impact, secret handling, rate limiting needs.

**Test plan** — list the test cases that must pass before this is mergeable (unit, integration, E2E).

**Open questions** — anything that needs a decision before implementation starts.

**Estimated complexity** — S / M / L / XL with one-sentence justification.

### 4. Wait for approval

End with:
> Plan complete. Review the above and reply "approved" to begin implementation with `/build-feature`, or provide feedback to revise.

Do NOT start writing code until the user explicitly approves the plan.