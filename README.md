# Devchat-AI

A production-grade AI coding assistant that lets developers have intelligent, context-aware conversations to accelerate software development.

## Overview

Devchat-AI provides a chat interface powered by large language models, enabling developers to get code suggestions, explanations, debugging help, and architectural guidance — with full conversation history and multi-session support.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 14, TypeScript, Tailwind CSS, shadcn/ui |
| Backend | FastAPI, Python 3.11+ |
| AI Orchestration | LangChain, LangGraph |
| Observability | LangSmith |
| Auth & Database | Supabase (Postgres + Auth) |
| Deployment | (TBD — see `infra/`) |

## Repository Structure

```
devchat-ai/
├── frontend/          # Next.js web application
├── backend/           # FastAPI application + AI orchestration
├── docs/              # Architecture, roadmap, and API documentation
├── infra/             # Infrastructure-as-code (Docker, CI/CD, cloud configs)
├── scripts/           # Developer utility scripts
├── .env.example       # Environment variable template
└── .gitignore
```

## MVP Scope

The first milestone delivers:

1. **Authentication** — Email/password login via Supabase Auth
2. **Chat sessions** — Create and switch between named chat threads
3. **Streaming responses** — Real-time token streaming from the AI model
4. **Persistent history** — All messages saved to Supabase Postgres

See [docs/ROADMAP.md](docs/ROADMAP.md) for the full product roadmap.

## Getting Started

### Prerequisites

- Node.js 20+
- Python 3.11+
- A Supabase project (free tier works for local dev)
- An Anthropic API key (or OpenAI key)

### Quick Start

```bash
# 1. Clone the repo
git clone <repo-url>
cd devchat-ai

# 2. Copy environment variables
cp .env.example .env
# Fill in your secrets in .env

# 3. Start the backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# 4. Start the frontend (new terminal)
cd frontend
npm install
npm run dev
```

Frontend: http://localhost:3000
Backend API: http://localhost:8000
API Docs: http://localhost:8000/docs

## Deployment

Frontend on Vercel, backend on Render/Railway/Fly.io (Docker), database on Supabase.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full deployment guide including Supabase migrations, CORS setup, environment variables, and common error fixes.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — system design and data flow
- [Deployment](docs/DEPLOYMENT.md) — production deployment guide
- [Roadmap](docs/ROADMAP.md) — phased feature plan
- [Frontend](frontend/README.md) — frontend setup and conventions
- [Backend](backend/README.md) — backend setup, API reference, and AI orchestration

## Contributing

1. Branch from `main` using `feat/<name>` or `fix/<name>` conventions
2. Open a PR with a clear description of the change and test plan
3. All PRs require passing CI checks before merge
