# Architecture

## System Overview

Devchat-AI is a client-server application. The browser talks exclusively to the Next.js frontend, which calls the FastAPI backend over HTTP. The backend orchestrates LLM calls via LangChain/LangGraph and persists state in Supabase Postgres.

```
┌─────────────────────────────────────────────────────────────┐
│                        Browser                              │
│                                                             │
│   ┌──────────────────────────────────────────────────────┐  │
│   │              Next.js Frontend (port 3000)            │  │
│   │  - React Server Components + Client Components       │  │
│   │  - Supabase JS client (Auth only)                    │  │
│   │  - Streaming via EventSource / ReadableStream        │  │
│   └──────────────────┬───────────────────────────────────┘  │
└──────────────────────┼──────────────────────────────────────┘
                       │ HTTPS / SSE
┌──────────────────────▼──────────────────────────────────────┐
│              FastAPI Backend (port 8000)                     │
│                                                             │
│   ┌─────────────┐   ┌──────────────────┐  ┌─────────────┐  │
│   │  Auth       │   │  Chat API        │  │  LangGraph  │  │
│   │  Middleware │   │  /chat/...       │  │  Agent      │  │
│   │  (JWT)      │   │  POST /message   │  │  (Runnable) │  │
│   └─────────────┘   └────────┬─────────┘  └──────┬──────┘  │
│                              │                   │          │
│   ┌──────────────────────────▼───────────────────▼──────┐  │
│   │                   Service Layer                      │  │
│   │   ChatService   │  MessageService  │  HistoryService │  │
│   └──────────────────────────┬───────────────────────────┘  │
└──────────────────────────────┼──────────────────────────────┘
                               │
       ┌───────────────────────┼────────────────────────┐
       │                       │                        │
┌──────▼──────┐       ┌────────▼───────┐      ┌────────▼──────┐
│  Supabase   │       │  Anthropic /   │      │  LangSmith    │
│  Postgres   │       │  OpenAI API    │      │  (Tracing)    │
│  (state)    │       │  (inference)   │      │               │
└─────────────┘       └────────────────┘      └───────────────┘
```

## Key Design Decisions

### Authentication

- Supabase Auth issues JWTs on login. The frontend stores the JWT in memory (not localStorage) and attaches it as a `Bearer` token to every API request.
- The FastAPI backend validates the JWT using the Supabase JWT secret — no separate auth service needed for MVP.
- Row-Level Security (RLS) policies on Supabase tables enforce that users can only read their own chats and messages.

### Streaming

- The backend endpoint `POST /api/chat/{chat_id}/message` returns a `StreamingResponse` using Server-Sent Events (SSE).
- LangGraph streams tokens as they arrive from the LLM. Each chunk is flushed immediately.
- The frontend consumes the stream using the Fetch API's `ReadableStream` and appends tokens to the message bubble in real time.
- After the stream closes, the complete assistant message is written to Supabase.

### AI Orchestration

- LangGraph manages the agent graph: `receive_message → retrieve_history → call_llm → stream_output`.
- LangChain's `ChatMessageHistory` (backed by Supabase) provides per-session memory.
- All LangChain/LangGraph runs are traced in LangSmith for debugging and cost monitoring.

### Data Model

```
users          (managed by Supabase Auth)
├── id         UUID PK
└── email      TEXT

chats
├── id         UUID PK
├── user_id    UUID FK → users.id
├── title      TEXT
├── created_at TIMESTAMPTZ
└── updated_at TIMESTAMPTZ

messages
├── id         UUID PK
├── chat_id    UUID FK → chats.id
├── role       TEXT  -- 'user' | 'assistant'
├── content    TEXT
└── created_at TIMESTAMPTZ
```

### Frontend Architecture

```
frontend/
├── app/                  # Next.js App Router
│   ├── (auth)/           # Login / signup routes (unauthenticated)
│   ├── (app)/            # Authenticated app shell
│   │   ├── chat/[id]/    # Chat thread view
│   │   └── layout.tsx    # Sidebar + session management
│   └── api/              # Next.js Route Handlers (proxy to backend if needed)
├── components/
│   ├── ui/               # shadcn/ui primitives (auto-generated)
│   ├── chat/             # ChatWindow, MessageBubble, InputBar
│   └── layout/           # Sidebar, Header
├── lib/
│   ├── supabase.ts       # Supabase client singleton
│   ├── api.ts            # Typed fetch wrappers for backend
│   └── hooks/            # useChat, useStream, useSession
└── types/                # Shared TypeScript types
```

### Backend Architecture

```
backend/
├── app/
│   ├── main.py           # FastAPI app, middleware, router registration
│   ├── config.py         # Settings via pydantic-settings
│   ├── api/
│   │   ├── auth.py       # JWT validation dependency
│   │   ├── chats.py      # CRUD routes for chat sessions
│   │   └── messages.py   # Message send + streaming route
│   ├── services/
│   │   ├── chat.py       # Business logic for chats
│   │   └── message.py    # Message persistence + history fetch
│   ├── agent/
│   │   ├── graph.py      # LangGraph state machine definition
│   │   ├── nodes.py      # Individual node functions (call_llm, etc.)
│   │   └── memory.py     # Supabase-backed ChatMessageHistory
│   └── db/
│       ├── supabase.py   # Supabase client singleton
│       └── models.py     # Pydantic models for DB rows
└── tests/
```

## Non-Goals (MVP)

- Multi-model switching (single model for MVP)
- File / image uploads
- Code execution sandbox
- Team / org features
- Self-hosted LLM inference
