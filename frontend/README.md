# Frontend — Devtalk AI

Next.js application using the App Router, TypeScript, and Tailwind CSS.

## Stack

- **Framework**: Next.js (App Router)
- **Language**: TypeScript (strict mode)
- **Styling**: Tailwind CSS
- **State**: React built-ins (no external state library for MVP)
- **Streaming**: Fetch API `ReadableStream` (planned)

## Setup

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) to view the app.

## Scripts

| Command | Description |
|---------|-------------|
| `npm run dev` | Start dev server with hot reload |
| `npm run build` | Production build |
| `npm run lint` | ESLint |
| `npm run type-check` | `tsc --noEmit` |

## Planned Directory Structure

```
frontend/
├── src/
│   └── app/
│       ├── (auth)/
│       │   ├── login/page.tsx
│       │   └── signup/page.tsx
│       ├── (app)/
│       │   ├── layout.tsx          # Authenticated shell with sidebar
│       │   └── chat/
│       │       ├── page.tsx
│       │       └── [id]/page.tsx
│       ├── layout.tsx              # Root layout
│       ├── page.tsx                # Landing page
│       └── globals.css
├── components/
│   ├── chat/
│   │   ├── ChatWindow.tsx
│   │   ├── MessageBubble.tsx
│   │   ├── InputBar.tsx
│   │   └── StreamingMessage.tsx
│   └── layout/
│       ├── Sidebar.tsx
│       └── Header.tsx
├── lib/
│   ├── api.ts
│   └── hooks/
│       ├── useChat.ts
│       └── useStream.ts
└── types/
    └── index.ts
```

## Environment Variables (planned)

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon/public key |
| `NEXT_PUBLIC_API_URL` | Backend base URL (e.g. `http://localhost:8000`) |

## Key Conventions

- **Server vs Client components**: default to Server Components; add `"use client"` only when browser APIs or event handlers are needed.
- **No secrets in frontend**: `SUPABASE_SERVICE_ROLE_KEY` and `ANTHROPIC_API_KEY` are backend-only.
- **Streaming**: will use `useStream.ts` to read SSE chunks and append to local state.
