# Deployment Guide

## Overview

| Layer | Service |
|-------|---------|
| Frontend | Vercel |
| Backend | Render / Railway / Fly.io (Docker) |
| Database | Supabase (Postgres + pgvector) |
| AI | Gemini API |
| Observability | LangSmith |

The frontend is a Next.js app deployed to Vercel. The backend is a FastAPI app packaged as a Docker container and deployed to any container host. Both connect to Supabase for persistence.

---

## A. Supabase Setup

1. Create a new project at [supabase.com](https://supabase.com).
2. Go to **Project Settings → Database** and note your connection string.
3. Go to **Project Settings → API** and copy:
   - **Project URL** → `SUPABASE_URL`
   - **service_role key** → `SUPABASE_SERVICE_ROLE_KEY` (backend only — never expose this)
4. In the Supabase SQL editor, run migrations **in order**:

```sql
-- Run each file from backend/migrations/ in order:
001_create_chat_tables.sql
002_create_uploaded_files_table.sql
003_create_file_chunks_table.sql
004_add_pgvector_embeddings.sql        -- enables pgvector extension
005_add_file_source_metadata.sql
006_add_github_import_metadata_indexes.sql
007_create_rate_limit_and_usage_tables.sql
```

5. Migration 004 enables the `pgvector` extension. If your Supabase plan does not support it, set `ENABLE_VECTOR_RAG=false` — keyword RAG still works.
6. `SUPABASE_SERVICE_ROLE_KEY` bypasses Row Level Security. It is **backend-only** and must never appear in any frontend file or `NEXT_PUBLIC_*` variable.

---

## B. Backend Deployment on Render

1. Push your repo to GitHub.
2. Go to [render.com](https://render.com) → **New Web Service**.
3. Connect your GitHub repo.
4. Set:
   - **Root Directory**: `backend`
   - **Environment**: `Docker`
   - **Dockerfile Path**: `./Dockerfile`
   - **Health Check Path**: `/health`
5. Add all environment variables from `backend/.env.production.example`:

| Variable | Value |
|----------|-------|
| `APP_ENV` | `production` |
| `FRONTEND_URL` | Your Vercel URL |
| `ALLOWED_ORIGINS` | Your Vercel URL (same or comma-separated for previews) |
| `GEMINI_API_KEY` | Your Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` |
| `DEFAULT_AI_PROVIDER` | `gemini` |
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Your service role key |
| `ENABLE_PERSISTENCE` | `true` |
| `ENABLE_VECTOR_RAG` | `true` |
| `LANGSMITH_TRACING` | `true` (optional) |
| `LANGSMITH_API_KEY` | Your LangSmith key (optional) |
| `LANGSMITH_PROJECT` | `devtalk-ai-prod` |

6. Render will build the Docker image and start the container. The `$PORT` env var is set automatically by Render.

---

## C. Backend Deployment on Railway

1. Go to [railway.app](https://railway.app) → **New Project → Deploy from GitHub repo**.
2. Select your repo.
3. Set the **Root Directory** to `backend` in the service settings.
4. Railway detects the `Dockerfile` automatically.
5. Add all environment variables (same as Render table above).
6. Railway sets `$PORT` automatically — the Dockerfile start command uses it.
7. Copy the generated Railway URL for use in `NEXT_PUBLIC_API_BASE_URL`.

---

## D. Backend Deployment with Docker (self-hosted / Fly.io)

**Build:**
```bash
docker build -t devtalk-ai-backend ./backend
```

**Run locally with an env file:**
```bash
docker run -p 8000:8000 --env-file backend/.env devtalk-ai-backend
```

**Run with explicit env vars:**
```bash
docker run -p 8000:8000 \
  -e APP_ENV=production \
  -e GEMINI_API_KEY=your-key \
  -e SUPABASE_URL=your-url \
  -e SUPABASE_SERVICE_ROLE_KEY=your-key \
  -e ENABLE_PERSISTENCE=true \
  -e FRONTEND_URL=https://your-frontend.vercel.app \
  devtalk-ai-backend
```

**Fly.io:**
```bash
cd backend
fly launch          # creates fly.toml
fly secrets set GEMINI_API_KEY=... SUPABASE_URL=... ...
fly deploy
```

The health check endpoint is `GET /health`. Configure Fly.io health checks to use it.

---

## E. Frontend Deployment on Vercel

1. Go to [vercel.com](https://vercel.com) → **Add New Project**.
2. Import your GitHub repo.
3. Set:
   - **Root Directory**: `frontend`
   - **Framework Preset**: Next.js (auto-detected)
4. Add environment variable:
   - `NEXT_PUBLIC_API_BASE_URL` = `https://your-backend.onrender.com` (no trailing slash)
5. Click **Deploy**.
6. Once deployed, copy the Vercel URL and set it as `FRONTEND_URL` and `ALLOWED_ORIGINS` in the backend service.

---

## F. CORS Setup

The backend uses `ALLOWED_ORIGINS` (comma-separated) to configure CORS. This must match the exact origin the browser sends — including scheme and no trailing slash.

**Single domain:**
```
ALLOWED_ORIGINS=https://devtalk-ai.vercel.app
```

**Multiple domains (prod + preview):**
```
ALLOWED_ORIGINS=https://devtalk-ai.vercel.app,https://devtalk-ai-git-main.vercel.app
```

**Common CORS error:**
```
Access to fetch at 'https://...' from origin 'https://...' has been blocked by CORS policy
```
Fix: Ensure `ALLOWED_ORIGINS` on the backend exactly matches the Vercel URL shown in your browser.

---

## G. Gemini API Setup

1. Get a key at [aistudio.google.com](https://aistudio.google.com).
2. Set `GEMINI_API_KEY` in backend environment variables.
3. The free tier has per-minute and per-day quota limits. For production use, set up billing.
4. Model env vars:
   - `GEMINI_MODEL=gemini-2.5-flash` (chat)
   - `GEMINI_EMBEDDING_MODEL=gemini-embedding-001` (vector RAG)

---

## H. LangSmith Observability (Optional)

LangSmith traces every LangGraph run, making it easy to debug AI behaviour in production.

1. Create a project at [smith.langchain.com](https://smith.langchain.com).
2. Copy your API key.
3. Set in backend:
   ```
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=your-key
   LANGSMITH_PROJECT=devtalk-ai-prod
   ```
4. All chat, RAG, and tool-calling runs will appear in the LangSmith dashboard.

---

## I. Health Checks

| Endpoint | What it checks |
|----------|---------------|
| `GET /health` | App is alive |
| `GET /observability/status` | Gemini, LangSmith, Supabase connectivity |
| `GET /api/usage/summary` | Token and cost usage (requires persistence) |

Use `GET /health` as the health check path in Render/Railway/Fly.io.

---

## J. Common Deployment Errors

| Error | Cause | Fix |
|-------|-------|-----|
| CORS blocked in browser | `ALLOWED_ORIGINS` mismatch | Set backend `ALLOWED_ORIGINS` to exact Vercel URL |
| `500` on all chat requests | Missing `GEMINI_API_KEY` | Add key to backend env vars |
| Chat works but history doesn't save | `ENABLE_PERSISTENCE=false` or Supabase keys missing | Set `ENABLE_PERSISTENCE=true` and add Supabase vars |
| Vector search returns no results | pgvector migration not run or `ENABLE_VECTOR_RAG=false` | Run migration 004 and set `ENABLE_VECTOR_RAG=true` |
| Frontend shows "Failed to fetch" | `NEXT_PUBLIC_API_BASE_URL` still points to `localhost` | Update Vercel env var to deployed backend URL |
| Backend fails to start: `address already in use` | `$PORT` not picked up | Start command must use `${PORT:-8000}` — Dockerfile already does this |
| SSE streaming cuts off | Proxy timeout (Render/Railway default 30s) | Add `STREAMING_TIMEOUT` or use chunked responses — already handled by FastAPI |
| `SUPABASE_SERVICE_ROLE_KEY` exposed | Added as `NEXT_PUBLIC_*` on Vercel | Remove immediately; this key bypasses RLS |

---

## K. Local Development (unchanged)

Local dev is unaffected by all the above changes. Run:

```bash
# Backend
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm run dev
```

The default `FRONTEND_URL=http://localhost:3000` in `backend/.env` keeps CORS working locally.
