# /review-code

Review a diff, file, or set of files for correctness, security, and quality.

## When to use

- Before opening a PR
- When asked to review someone else's code
- After a large refactor to sanity-check the result
- Any time you want a second opinion on a specific file

## What to provide

Specify what to review:
```
/review-code                          # review current git diff
/review-code backend/app/api/messages.py
/review-code frontend/components/chat/ChatWindow.tsx
/review-code --security               # security-focused pass only
```

---

## Instructions

### 1. Gather context
- If no file is specified, run `git diff` to get the current unstaged diff, and `git diff --staged` for staged changes.
- Read each file being reviewed in full — never review a partial excerpt.
- Read `CLAUDE.md` for project rules before evaluating.

### 2. Correctness pass

Check for logic bugs:
- Off-by-one errors, incorrect null/undefined handling
- Race conditions in async code
- Missing error handling on I/O operations (DB, HTTP, file)
- Incorrect HTTP status codes
- State mutations that should be immutable
- Incorrect JWT claim usage (e.g., trusting user-supplied `user_id` instead of token claim)
- Missing `await` on async calls
- Supabase queries that fetch more rows than needed (missing `.limit()`)
- Stream not properly closed on error

### 3. Security pass

Flag any of the following as **CRITICAL**:
- Hardcoded secrets, keys, or passwords
- Missing `get_current_user` dependency on a route that should be authenticated
- SQL/NoSQL injection via unsanitised input (even with Supabase client, check for raw query construction)
- Secrets or PII logged to stdout/stderr
- CORS misconfiguration (`allow_origins=["*"]` in production)
- RLS bypassed via service role in user-facing code
- File uploads without server-side MIME type and size validation
- Exposed stack traces or internal error details in API responses
- `NEXT_PUBLIC_` env vars containing secrets

Flag any of the following as **WARNING**:
- Overly broad RLS policies (e.g., `true` for select)
- Missing rate limiting on LLM-calling or expensive endpoints
- API keys returned in full in responses (should show only last 4 chars)
- Missing input validation on user-supplied data
- Auth tokens stored in localStorage

### 4. Quality pass

Flag with severity **SUGGESTION**:
- Functions longer than 40 lines (extract helpers)
- Duplicate logic that could be a shared utility
- TypeScript `any` types or untyped Python dicts
- Missing loading / error / empty states in frontend components
- Raw `fetch` calls outside `lib/api.ts`
- Direct DB access from a route handler (should go through service)
- Missing type annotations on public functions
- Unnecessary comments that restate what the code does

### 5. Format findings

Group findings by file. For each finding:

```
[CRITICAL|WARNING|SUGGESTION] file:line — short description
  Why: one sentence explaining the risk or issue
  Fix: one sentence or code snippet showing the correction
```

### 6. Summary

End with:
- Total count by severity: `X critical, Y warnings, Z suggestions`
- Overall verdict: **Approve** / **Approve with suggestions** / **Request changes**
- The single most important thing to fix before merging (if any)