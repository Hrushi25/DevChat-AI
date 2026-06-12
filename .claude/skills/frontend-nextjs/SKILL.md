# Skill: Frontend — Next.js + TypeScript

Reference guide for building the Devtalk AI frontend. Read this before implementing any frontend feature.

## App Router Conventions

### Server vs Client Components

Default to Server Components. Add `"use client"` only when you need:
- `useState`, `useEffect`, or other React hooks
- Browser APIs (`window`, `document`, `localStorage`)
- Event handlers (`onClick`, `onChange`)

```typescript
// Server Component (default) — no directive needed
export default async function ChatPage({ params }: { params: { id: string } }) {
  const chat = await fetchChat(params.id); // runs on server
  return <ChatWindow initialChat={chat} />;
}

// Client Component — explicit directive required
"use client";
export function InputBar({ onSubmit }: { onSubmit: (msg: string) => void }) {
  const [value, setValue] = useState("");
  ...
}
```

### Route Structure

```
app/
├── (auth)/                    # Route group — unauthenticated
│   ├── login/page.tsx
│   └── signup/page.tsx
├── (app)/                     # Route group — requires auth
│   ├── layout.tsx             # Auth check + sidebar wrapper
│   ├── chat/
│   │   ├── page.tsx           # Empty state / redirect to first chat
│   │   └── [id]/page.tsx      # Active chat thread
│   └── settings/page.tsx
├── layout.tsx                 # Root layout: fonts, global providers
└── globals.css
```

The `(app)/layout.tsx` must verify the session and redirect to `/login` if unauthenticated. Use Supabase middleware for this.

### Middleware (Auth Guard)

```typescript
// middleware.ts (root)
import { createServerClient } from "@supabase/ssr";
import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export async function middleware(request: NextRequest) {
  const response = NextResponse.next();
  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { /* cookie helpers */ } }
  );
  const { data: { session } } = await supabase.auth.getSession();
  if (!session && request.nextUrl.pathname.startsWith("/chat")) {
    return NextResponse.redirect(new URL("/login", request.url));
  }
  return response;
}

export const config = { matcher: ["/(app)/:path*"] };
```

## Supabase Auth (SSR Pattern)

Use `@supabase/ssr` — not `@supabase/supabase-js` directly. This handles cookie-based sessions correctly in Next.js.

```typescript
// lib/supabase.ts — browser client (for Client Components)
import { createBrowserClient } from "@supabase/ssr";
export const supabase = createBrowserClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!
);

// lib/supabase-server.ts — server client (for Server Components / Route Handlers)
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";
export function createSupabaseServerClient() {
  const cookieStore = cookies();
  return createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    { cookies: { get: (name) => cookieStore.get(name)?.value } }
  );
}
```

**JWT for backend API calls**: retrieve from the Supabase session, attach as `Authorization: Bearer <token>`.

```typescript
// lib/api.ts
async function getAuthHeader(): Promise<HeadersInit> {
  const { data: { session } } = await supabase.auth.getSession();
  if (!session) throw new Error("Not authenticated");
  return { Authorization: `Bearer ${session.access_token}` };
}
```

## Streaming Responses

```typescript
// lib/hooks/useStream.ts
export function useStream() {
  const [content, setContent] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);

  const stream = async (url: string, body: object) => {
    setIsStreaming(true);
    setContent("");
    const headers = await getAuthHeader();
    const response = await fetch(url, {
      method: "POST",
      headers: { ...headers, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!response.body) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      const chunk = decoder.decode(value, { stream: true });
      // Parse SSE: each line is "data: <token>"
      chunk.split("\n").forEach((line) => {
        if (line.startsWith("data: ") && line !== "data: [DONE]") {
          setContent((prev) => prev + line.slice(6));
        }
      });
    }
    setIsStreaming(false);
  };

  return { content, isStreaming, stream };
}
```

## API Client Pattern

All backend calls go through `lib/api.ts`. Never use raw `fetch` in components.

```typescript
// lib/api.ts
const BASE = process.env.NEXT_PUBLIC_API_URL;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = await getAuthHeader();
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...headers, ...init?.headers },
  });
  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, error.detail);
  }
  return res.json();
}

export const api = {
  listChats: () => request<Chat[]>("/api/chats"),
  createChat: (title: string) => request<Chat>("/api/chats", { method: "POST", body: JSON.stringify({ title }) }),
  getMessages: (chatId: string) => request<Message[]>(`/api/chats/${chatId}/messages`),
};
```

## Component Patterns

### Data states — always handle all three

```typescript
export function ChatList() {
  const { chats, isLoading, error } = useChats();
  if (isLoading) return <ChatListSkeleton />;
  if (error) return <ErrorMessage message={error.message} />;
  if (chats.length === 0) return <EmptyState />;
  return <ul>{chats.map((c) => <ChatItem key={c.id} chat={c} />)}</ul>;
}
```

### shadcn/ui

Add components via CLI only:
```bash
npx shadcn@latest add button
npx shadcn@latest add textarea
npx shadcn@latest add dialog
```

Do not edit files in `components/ui/` manually.

## TypeScript Rules

- Strict mode on. Zero `any` types.
- Define shared types in `types/index.ts`:

```typescript
export interface Chat {
  id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  chat_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
}
```

- Use `interface` for object shapes, `type` for unions and aliases.

## Environment Variables

| Variable | Scope | Purpose |
|----------|-------|---------|
| `NEXT_PUBLIC_SUPABASE_URL` | Browser | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Browser | Supabase public key |
| `NEXT_PUBLIC_API_URL` | Browser | FastAPI base URL |

All other variables (no `NEXT_PUBLIC_` prefix) are server-only. Never put secrets in `NEXT_PUBLIC_` vars.