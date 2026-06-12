# Skill: Claude Code Workflow

Reference guide for working effectively with Claude Code on the Devtalk AI project.

## Project Commands (Slash Commands)

These are defined in `.claude/commands/`. Use them by typing the command name in Claude Code:

| Command | Trigger | Purpose |
|---------|---------|---------|
| `/plan-feature` | Before writing code | Produce a written, reviewable plan |
| `/build-feature` | After plan approved | Implement end-to-end following conventions |
| `/review-code` | Before PR or on-demand | Correctness + security + quality review |
| `/write-tests` | After implementation | Generate tests for new or existing code |
| `/debug-error` | On error or test failure | Diagnose root cause and fix |
| `/update-docs` | After code changes | Keep docs in sync with code |
| `/security-review` | Before merging sensitive changes | Full security audit |

## Effective Prompting Patterns

### Scoped requests work better than open-ended ones

```
# Too broad — Claude will have to guess what you want
"Implement the chat feature"

# Scoped — clear target and constraints
"Implement ChatService.create() in backend/app/services/chat.py.
 It should insert a row into the chats table, enforce the user_id from the
 JWT claim (not from the request body), and return a Chat Pydantic model."
```

### Provide error context with stack traces

```
# Minimal — often not enough to diagnose
"The stream isn't working"

# With context
"The SSE stream from POST /api/chats/{id}/messages connects and immediately closes.
 Browser network tab shows status 200, 0 bytes. Backend logs show no error.
 Stack: FastAPI 0.111, Python 3.11, running locally with uvicorn --reload."
```

### Reference specific files and line numbers

```
"In backend/app/api/deps.py:34, the JWT decode catches jwt.InvalidTokenError
 but misses jwt.ExpiredSignatureError — they're separate exceptions in PyJWT 2.x.
 Add explicit handling for ExpiredSignatureError returning 401."
```

## Workflow: Feature Development Cycle

```
1. /plan-feature <description>
   → Review plan, ask questions, approve

2. /build-feature
   → Claude implements in the order: DB → backend models → services → routes → tests → frontend

3. /write-tests (if not done in step 2)
   → Add missing tests

4. /review-code
   → Review diff before opening PR

5. /security-review (for auth/DB/file/AI changes)
   → Security audit

6. /update-docs
   → Keep ARCHITECTURE.md, README, .env.example in sync

7. Open PR
```

## CLAUDE.md Conventions

Claude reads `CLAUDE.md` at the start of every session. Keep it:
- Factually accurate (update it when rules change)
- Concise — long CLAUDE.md files dilute the important rules
- Structural, not tutorial-style — point to skill files for domain details

If a rule is violated repeatedly in a session, consider whether it needs to be promoted to CLAUDE.md.

## When to use Skills

Skills are reference documents — read them before implementing in a domain:

```
"Before implementing the document upload endpoint,
 read .claude/skills/rag-pipeline/SKILL.md and .claude/skills/supabase-db/SKILL.md"
```

You can also reference skills explicitly in your prompt:
```
"Following the pattern in .claude/skills/backend-fastapi/SKILL.md,
 add a PATCH /api/chats/{id} endpoint to rename a chat."
```

## Git Workflow with Claude Code

```bash
# Claude Code respects git state — always be on the right branch before asking for code
git checkout -b feat/document-upload

# Claude Code reads git diff for /review-code
git add -p   # stage only the relevant hunks before reviewing

# Never ask Claude to force push or skip hooks
# Never ask Claude to commit secrets or .env files
```

## What Claude Code Should and Should Not Do

**Claude Code should:**
- Read any file before editing it
- Run quality gates (`ruff`, `mypy`, `tsc`, `pytest`) after changes
- Write tests alongside or immediately after implementation
- Ask for clarification when scope is ambiguous
- Prefer editing existing files to creating new ones

**Claude Code should not:**
- Create new abstraction layers not in the plan
- Add dependencies not discussed
- Generate `.env` values or print secret contents
- Skip linting/type-checking steps
- Commit files not explicitly requested

## Memory and Context

Claude Code doesn't remember previous sessions. When starting a new session:

1. Reference `CLAUDE.md` — it's loaded automatically.
2. For complex ongoing work, paste the relevant plan or last session summary.
3. Point to the specific files being worked on so Claude has context.

For very long sessions, proactively summarise:
```
"Summarise what we've implemented so far so I can paste it into a new session if needed."
```

## Debugging Claude Code Behaviour

If Claude is doing something unexpected:
- Check whether `CLAUDE.md` has a conflicting rule
- Check the relevant skill file for the authoritative pattern
- Be explicit: "Do X. Do not do Y. Stop after Z."

If a command isn't working as expected, read its definition in `.claude/commands/<command>.md` and adjust it.