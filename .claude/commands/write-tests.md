# /write-tests

Generate tests for existing or new code following project testing conventions.

## When to use

- After implementing a feature (backend services, API routes, frontend hooks, components)
- When a bug is fixed — add a regression test
- When test coverage is missing and needs to be added retroactively

## What to provide

Specify what to test:
```
/write-tests backend/app/services/chat.py
/write-tests backend/app/api/messages.py
/write-tests frontend/lib/hooks/useStream.ts
/write-tests frontend/components/chat/ChatWindow.tsx
/write-tests --e2e send-message         # Playwright E2E scenario
```

---

## Instructions

### 1. Read before writing

- Read the target file in full.
- Read existing tests in the same directory to match style and fixture patterns.
- Read `CLAUDE.md` for testing rules.
- Read the relevant skill file for the domain.

### 2. Backend tests (pytest)

**Rules:**
- Use real Supabase test project — **no database mocking** (mock/prod divergence has caused production failures).
- Use `pytest-asyncio` for async routes and services.
- Fixtures in `conftest.py`: authenticated test user, test chat, test message.
- Each test creates its own data and cleans up after itself (use `yield` fixtures with teardown).
- Test files mirror source: `app/services/chat.py` → `tests/services/test_chat.py`.

**Coverage targets for each module:**

For a **service**:
- Happy path (correct input → expected output)
- Not-found cases (missing ID → raises expected error)
- Authorization boundary (another user's resource → raises 403)
- Invalid input (bad types, empty strings where not allowed)

For an **API route**:
- Unauthenticated request → 401
- Valid request → correct response shape and status code
- Malformed request body → 422
- Resource owned by another user → 403 or 404

**Test structure:**
```python
async def test_create_chat_returns_chat_with_id(client, auth_headers):
    response = await client.post("/api/chats", json={"title": "Test"}, headers=auth_headers)
    assert response.status_code == 201
    data = response.json()
    assert data["id"]
    assert data["title"] == "Test"
```

### 3. Frontend unit tests (Vitest)

**Rules:**
- Test hooks and utility functions, not component rendering (use Playwright for component-level behaviour).
- Mock `lib/api.ts` at the module level — do not mock `fetch` directly.
- Use `@testing-library/react` for hook tests via `renderHook`.

**Coverage targets:**
- Hook: each state transition (loading → data, loading → error)
- Utility: each branch (edge cases, empty inputs, malformed inputs)
- API client wrapper: correct URL construction, headers, error parsing

**Test structure:**
```typescript
it('useChat returns empty array on 200 with no chats', async () => {
  vi.mocked(api.listChats).mockResolvedValue([]);
  const { result } = renderHook(() => useChat());
  await waitFor(() => expect(result.current.chats).toEqual([]));
});
```

### 4. E2E tests (Playwright)

**Rules:**
- Use a dedicated test user (credentials from env: `TEST_USER_EMAIL`, `TEST_USER_PASSWORD`).
- Never use `page.waitForTimeout()` — use `page.waitForSelector()` or `expect(locator).toBeVisible()`.
- Tests must be independent — no shared state between test files.

**Required scenarios:**
- `auth.spec.ts` — login, logout, protected route redirect
- `chat.spec.ts` — create chat, send message, see streamed response, reload and see history
- For each new feature — one happy-path E2E scenario

**Test structure:**
```typescript
test('user can send a message and see a streamed response', async ({ page }) => {
  await loginAs(page, testUser);
  await page.click('[data-testid="new-chat"]');
  await page.fill('[data-testid="message-input"]', 'Hello');
  await page.keyboard.press('Enter');
  await expect(page.locator('[data-testid="assistant-message"]')).toBeVisible();
});
```

### 5. After writing tests

Run them and confirm they pass:
```bash
# Backend
cd backend && pytest tests/path/to/new_test.py -v

# Frontend unit
cd frontend && npm run test -- path/to/new.test.ts

# E2E
cd frontend && npx playwright test tests/e2e/new.spec.ts
```

Report: number of tests written, pass/fail status, and any gaps in coverage that were intentionally skipped.