# /debug-error

Diagnose and fix a bug or error in Devtalk AI.

## When to use

- A runtime error or exception you can't immediately explain
- A test is failing and the cause is unclear
- Unexpected behaviour in the UI, streaming, or AI agent
- A Supabase query returning wrong results

## What to provide

Paste the error. Include:
- The full stack trace or error message
- The file and line number if known
- What you were doing when it occurred
- What you expected vs. what happened

Example:
```
/debug-error
FastAPI 500: "JWT decode error: Signature has expired"
Happens on every request after ~1 hour of the app being open.
Expected: requests should keep working for the session lifetime.
```

---

## Instructions

### 1. Understand the error before touching code

- Read the full stack trace carefully. Do not skip frames.
- Identify the error category:
  - **Auth/JWT** — token validation, expiry, wrong secret
  - **Database** — RLS policy block, constraint violation, wrong query
  - **Streaming** — SSE connection dropped, stream not flushed, buffer issues
  - **LangGraph/LLM** — graph state mismatch, API rate limit, context length exceeded
  - **Type error** — TypeScript or Python type mismatch caught at runtime
  - **Network** — CORS, wrong base URL, missing header
  - **Environment** — missing env var, wrong value loaded

### 2. Read relevant files before hypothesising

Read the files mentioned in the stack trace. Do not guess the cause from the error message alone — read the actual code.

### 3. Form and test hypotheses

State your hypotheses explicitly, ordered by likelihood:
```
Hypothesis 1 (most likely): [what and why]
Hypothesis 2: ...
```

For each hypothesis, identify what evidence would confirm or rule it out before making changes.

### 4. Common patterns and their fixes in this stack

**JWT expired / token refresh not working**
- Check `@supabase/ssr` session refresh middleware in `frontend/middleware.ts`.
- The frontend must call `supabase.auth.getSession()` on each request to refresh automatically.
- Backend must return 401 (not 403) on expired token so the frontend retriggers login.

**Supabase RLS blocking a valid request**
- Test with service role key directly in Supabase SQL editor to confirm data exists.
- Check the RLS policy: `auth.uid() = user_id` is the correct pattern.
- Ensure the request carries the anon key (not service role key) so RLS is applied.
- Use `EXPLAIN` in Supabase to see which policy matched.

**SSE stream hangs or never closes**
- Check that `StreamingResponse` in FastAPI yields a final `data: [DONE]\n\n` sentinel.
- Confirm the frontend's `ReadableStream` reader has a `done` check in its loop.
- Ensure FastAPI is not buffering (set `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`).

**LangGraph state error**
- Print the full state at each node boundary by adding a temporary debug node.
- Check that all required state keys are initialised in the `GraphState` TypedDict.
- Confirm the graph compiles without error: `graph.compile()` in isolation.

**CORS error in browser**
- Check `allow_origins` in `app/main.py` — must include the frontend origin explicitly.
- Preflight (OPTIONS) requests must be handled: ensure `allow_methods=["*"]` or explicitly list methods.
- Never set `allow_origins=["*"]` in production (security rule).

**Environment variable missing**
- Check `config.py` (backend) for the variable name — it may differ from `.env.example`.
- Run `printenv | grep <VAR_NAME>` in the terminal to confirm it is loaded (do not print the value in code).
- Verify `.env` is in the right directory (backend vs. root).

### 5. Apply the minimal fix

- Fix the root cause, not just the symptom.
- Do not add error suppression (`try/except: pass`, empty catch blocks) to hide the error.
- Do not use `--no-verify` to skip failing hooks — fix the underlying issue.
- If the fix is more than 20 lines, check whether `/plan-feature` is the right tool instead.

### 6. Add a regression test

After fixing, write a test that would have caught this bug. Reference `/write-tests` for the format.

### 7. Report

- Root cause (one sentence)
- Fix applied (files changed, what changed)
- How to verify the fix
- Regression test added (file and test name)