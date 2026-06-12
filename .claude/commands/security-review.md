# /security-review

Audit code changes for security vulnerabilities before merging to production.

## When to use

- Before merging any PR that touches auth, database access, file uploads, or AI/LLM endpoints
- After adding a new API endpoint or Supabase table
- When adding a new third-party dependency
- Periodically on the full codebase (monthly cadence recommended)

## What to provide

```
/security-review                          # audit current git diff
/security-review backend/app/api/
/security-review backend/app/api/messages.py frontend/lib/api.ts
/security-review --full                   # full codebase audit
```

---

## Instructions

### 1. Gather scope

- If no target specified, run `git diff main...HEAD` to get the current branch diff.
- Read each file in scope completely — do not review excerpts.
- Read `CLAUDE.md` security rules for project-specific requirements.

### 2. Authentication & Authorization

**Check every API endpoint:**
- [ ] `get_current_user` dependency applied — no route is accidentally public
- [ ] User can only access their own resources (`WHERE user_id = auth.uid()`)
- [ ] User-supplied resource IDs are validated against JWT claims, not trusted as-is
- [ ] JWT validation uses `SUPABASE_JWT_SECRET` from env, not hardcoded
- [ ] 401 returned for missing/invalid token (not 403 or 500)
- [ ] 403 returned for valid token but wrong user (not 404 leaking resource existence, unless intentional)

**Supabase RLS:**
- [ ] RLS is enabled on every new table (`ALTER TABLE x ENABLE ROW LEVEL SECURITY`)
- [ ] SELECT policy: `auth.uid() = user_id` or equivalent — not `true`
- [ ] INSERT policy: `auth.uid() = user_id` for any user_id column
- [ ] UPDATE/DELETE policy: user can only modify their own rows
- [ ] Service role is not used in user-facing code paths (only migrations and background jobs)
- [ ] No raw SQL constructed from user input passed to Supabase `rpc()`

### 3. Secret Handling

- [ ] No hardcoded API keys, passwords, or tokens in any file
- [ ] No secrets in git-tracked files (check `.env.example` has only placeholders)
- [ ] No `NEXT_PUBLIC_` env vars containing secrets (all `NEXT_PUBLIC_*` values are browser-visible)
- [ ] `SUPABASE_SERVICE_ROLE_KEY` referenced only in backend files
- [ ] Logging statements do not print request bodies, headers, or env vars that may contain secrets
- [ ] API keys in responses are redacted (show only last 4 chars: `sk-...abcd`)

### 4. Input Validation & Injection

- [ ] All user inputs validated via Pydantic (backend) or Zod (frontend)
- [ ] No raw string interpolation in Supabase queries
- [ ] File uploads: MIME type validated server-side (not just by extension or client claim)
- [ ] File uploads: size limit enforced server-side
- [ ] File uploads: stored in a path the user cannot predict or enumerate
- [ ] LLM prompt inputs: no unescaped user content injected directly into system prompts
- [ ] No `eval()` or dynamic code execution from user input

### 5. Transport & API Security

- [ ] CORS `allow_origins` is an explicit allowlist — no `["*"]` in production config
- [ ] Sensitive endpoints have or are planned for rate limiting
- [ ] Error responses do not expose stack traces, file paths, or internal IDs to the client
- [ ] HTTP-only cookies used for session storage (not localStorage) — applies to Supabase SSR setup
- [ ] HTTPS enforced in production (check infra/deployment config)

### 6. Dependencies

For any new package added in this diff:
- [ ] Check the package on `npmjs.com` or `pypi.org` — verify it is the correct, non-typosquatted package
- [ ] Run `npm audit` or `pip-audit` and note any high/critical CVEs
- [ ] Flag any package that requires broad filesystem or network permissions without clear justification

### 7. LLM-Specific Risks

- [ ] System prompts do not expose internal instructions that could be used for jailbreaking
- [ ] User input is not passed to `exec()`, shell commands, or code interpreters without sandboxing
- [ ] LLM output is not directly rendered as HTML (risk of XSS via model-generated content) — use markdown renderer with sanitisation
- [ ] LangSmith traces do not log full message content in production if messages may contain PII

### 8. Format findings

Use the same format as `/review-code`:

```
[CRITICAL|WARNING|INFO] file:line — short description
  Risk: one sentence on what an attacker could do
  Fix: specific remediation step or code change
```

**CRITICAL** — exploitable now; must fix before merge
**WARNING** — significant risk; should fix in this PR or immediately after
**INFO** — defence-in-depth improvement; fix in next sprint

### 9. Summary

```
Security Review Summary
=======================
Critical:  X
Warnings:  Y
Info:      Z

Verdict: [PASS | PASS WITH CONDITIONS | BLOCK]

Conditions (if any):
- ...

Top priority fix:
- ...
```

A **BLOCK** verdict means at least one CRITICAL finding must be resolved before this code ships.