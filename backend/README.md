# Backend — Devtalk AI

FastAPI application (Python 3.11+) serving the Devtalk AI backend.

## Stack

- **Framework**: FastAPI
- **Language**: Python 3.11+
- **Config**: `pydantic-settings`
- **AI providers**: LangChain (`langchain-google-genai` for Gemini, local echo for development)
- **Orchestration**: LangGraph — both chat endpoints use the graph module; non-streaming uses `chat_graph` (StateGraph), streaming uses `stream_chat_response` (async generator sharing the same validation and provider logic)
- **Persistence**: Supabase Postgres (optional — app runs without it)
- **Observability**: LangSmith tracing (optional — app runs without it)
- **Tests**: pytest + httpx (async)

Planned additions (future milestones): Anthropic Claude, Supabase Auth + RLS.

## Directory Structure

```
backend/
├── app/
│   ├── main.py              # App factory, CORS, router registration, LangSmith init
│   ├── api/
│   │   └── routes/
│   │       ├── chat.py              # POST /api/chat and /api/chat/stream
│   │       ├── chats.py             # GET /api/chats, /api/chats/{id}/messages, /api/chats/{id}/files
│   │       ├── files.py             # POST /api/files/upload, GET /api/files/{id}/chunks
│   │       ├── github.py            # POST /api/github/repos, /tree, /import-file
│   │       ├── health.py            # GET / and GET /health
│   │       └── observability.py     # GET /observability/status
│   ├── core/
│   │   └── config.py        # pydantic-settings config
│   ├── schemas/
│   │   ├── chat.py          # ChatRequest, ChatResponse, UsageInfo, MessageItem
│   │   ├── files.py         # FileUploadResponse, ChatFileItem, FileChunkItem, etc.
│   │   └── github.py        # RepoListRequest/Response, TreeRequest/Response, ImportFileRequest/Response
│   └── services/
│       ├── token_usage.py   # Token estimation helpers
│       ├── ai_providers/
│       │   ├── base.py          # BaseAIProvider interface
│       │   ├── local_provider.py  # Echo simulator (no key required)
│       │   └── gemini_provider.py # LangChain ChatGoogleGenerativeAI
│       ├── database/
│       │   ├── supabase_client.py      # Client factory, is_persistence_enabled()
│       │   ├── chat_repository.py      # create_chat, save_message, list_chats, get_messages
│       │   ├── file_repository.py      # save_uploaded_file, get_uploaded_file, list/attach helpers
│       │   └── file_chunk_repository.py # save_file_chunks, get_chunks_for_file, get_chunks_for_chat
│       ├── files/
│       │   └── file_processor.py    # process_upload: validates, extracts text, builds preview
│       ├── github/
│       │   ├── github_client.py     # GitHub REST API calls (list_repositories, get_repository_tree, get_file_content)
│       │   └── github_service.py    # fetch_repositories, fetch_tree, fetch_file — extension filtering + preview
│       ├── mcp/
│       │   ├── types.py             # TypedDicts: GitHubImportResult, GitHubMCPToolResult, …
│       │   └── github_mcp.py        # MCP-style tools: import_file, import_folder, index_repo, dispatch_mcp_tool
│       ├── graphs/
│       │   └── chat_graph.py    # LangGraph StateGraph (9 nodes) + streaming generators
│       ├── tools/
│       │   ├── base.py              # ToolResult TypedDict, make_error helper
│       │   ├── tool_router.py       # decide_required_tools — deterministic tool selection
│       │   ├── rag_tools.py         # retrieve_context_tool (vector + keyword)
│       │   ├── file_tools.py        # list_chat_files_tool, get_file_metadata_tool
│       │   ├── github_tools.py      # list_github_files_for_chat_tool, retrieve_github_repo_context_tool
│       │   └── langchain_tools.py   # LangChain StructuredTool wrappers for native model tool calling
│       ├── limits/
│       │   ├── rate_limiter.py   # check/record per-user daily limits (messages, uploads, imports)
│       │   └── budget_tracker.py # log_usage, get_daily_usage_summary, check_daily_budget
│       ├── observability/
│       │   └── langsmith.py     # configure_langsmith(), is_langsmith_enabled()
│       └── rag/
│           ├── chunker.py           # chunk_text: character-based overlapping chunks
│           ├── keyword_retriever.py # score_chunk + retrieve_relevant_chunks (RAG v1)
│           ├── context_builder.py   # build_rag_context: formats chunks into a prompt block
│           ├── embeddings.py        # generate_embedding: Gemini embeddings via LangChain (RAG v2)
│           └── vector_retriever.py  # retrieve_semantic_chunks: pgvector cosine search + keyword fallback
├── migrations/
│   ├── 001_create_chat_tables.sql           # chats + messages
│   ├── 002_create_uploaded_files_table.sql  # uploaded_files
│   ├── 003_create_file_chunks_table.sql     # file_chunks (RAG v1)
│   ├── 004_add_pgvector_embeddings.sql              # pgvector extension + embedding columns + match function (RAG v2)
│   ├── 005_add_file_source_metadata.sql             # source columns on uploaded_files (GitHub import)
│   ├── 006_add_github_import_metadata_indexes.sql   # (chat_id, source) index on uploaded_files
│   └── 007_create_rate_limit_and_usage_tables.sql   # usage_logs + rate_limit_events tables
├── tests/
│   ├── test_chat.py
│   ├── test_chat_graph.py
│   ├── test_files.py
│   ├── test_file_persistence.py
│   ├── test_github.py           # GitHub routes: missing token, repo list, tree, import-file
│   ├── test_tool_calling.py          # decide_required_tools, graph tool integration, sources in response
│   ├── test_native_tool_calling.py   # LangChain tool schemas, execute_model_tool_calls, streaming fallback
│   ├── test_health.py
│   ├── test_observability.py
│   ├── test_persistence.py
│   └── test_rag.py              # RAG v1 + v2 unit tests (chunker, retriever, embeddings, vector)
├── .env.example
├── requirements.txt
├── pyproject.toml           # pytest config
└── README.md
```

## Setup

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Run

**Local development:**
```bash
uvicorn app.main:app --reload
```

**Production (Docker / Render / Railway):**
```bash
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```

The `Dockerfile` at `backend/Dockerfile` uses this command. Platforms that set `$PORT` automatically (Render, Railway, Fly.io) will pick up the right port.

Server starts at [http://localhost:8000](http://localhost:8000).  
Interactive API docs at [http://localhost:8000/docs](http://localhost:8000/docs).

## Test

```bash
pytest
pytest -v                        # verbose output
pytest tests/test_health.py      # single file
```

## Chat Architecture

Both chat endpoints are orchestrated through `app/services/graphs/chat_graph.py`.

**Non-streaming** (`POST /api/chat`) uses a LangGraph `StateGraph`:
```
START → validate_input → call_provider → build_response → END
                ↓ (invalid input or missing key)
           build_response → END
```
`ChatState` carries `message`, `provider`, `reply`, `usage`, `error`, and `error_status`. Each node returns only the keys it changes; LangGraph merges the partial updates.

**Streaming** (`POST /api/chat/stream`) uses `stream_chat_response`, an async generator that reuses the same `_validate` helper as the graph, then streams token chunks from the provider and emits SSE events:
```
validate input → stream provider chunks as text-delta events → emit finish event
     ↓ (invalid)
emit error event + finish event
```
Because `StreamingResponse` commits HTTP 200 before the generator runs, provider errors during streaming are communicated as SSE `{"type":"error"}` events rather than HTTP status codes.

**Persistence** is layered on top in the route handlers. If `ENABLE_PERSISTENCE=true`, the route creates (or reuses) a chat, saves the user message before calling the provider, and saves the assistant message after. The streaming route wraps `stream_chat_response` in a thin `_streamed_with_persistence` generator that accumulates chunks and injects `chat_id` into the finish event.

## Available Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Root — confirms backend is running |
| `GET` | `/health` | Health check |
| `POST` | `/api/chat` | Non-streaming chat (LangGraph StateGraph) |
| `POST` | `/api/chat/stream` | Streaming chat (SSE) |
| `GET` | `/api/chats` | List chats for `DEV_USER_ID` |
| `GET` | `/api/chats/{id}/messages` | Messages for a chat |
| `GET` | `/api/chats/{id}/files` | Files attached to a chat |
| `POST` | `/api/files/upload` | Upload a text/code file; chunks it when persistence on |
| `GET` | `/api/files/{id}/chunks` | List chunk metadata for an uploaded file |
| `POST` | `/api/github/repos` | List GitHub repositories for the provided PAT |
| `POST` | `/api/github/tree` | Browse files/folders in a repository at a given path |
| `POST` | `/api/github/import-file` | Fetch a GitHub file and inject it into the RAG pipeline |
| `POST` | `/api/github/import-folder` | Recursively import all supported files in a folder (max 25) |
| `POST` | `/api/github/index-repo` | Index the entire repository from root (max 50 files) |
| `POST` | `/api/github/mcp/tool` | Generic MCP-style tool dispatch (list/tree/import/folder/index) |
| `GET` | `/api/usage/summary` | Today's token/cost usage + rate limit config for `DEV_USER_ID` |
| `GET` | `/observability/status` | LangSmith tracing status (no key exposed) |
| `GET` | `/docs` | Auto-generated Swagger UI |
| `GET` | `/redoc` | ReDoc API reference |

### Response Examples

`GET /`
```json
{"message": "Devtalk AI Backend is running", "status": "ok"}
```

`GET /health`
```json
{"status": "healthy", "service": "devtalk-ai-backend"}
```

## Environment Variables

Create a `backend/.env` file (git-ignored) to configure the app. See `.env.example` for the full list.

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_NAME` | `Devtalk AI Backend` | Application name |
| `APP_ENV` | `development` | Environment (`development` / `production`) |
| `FRONTEND_URL` | `http://localhost:3000` | Allowed CORS origin |
| `GEMINI_API_KEY` | _(empty)_ | Google Gemini API key — get one at aistudio.google.com |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `DEFAULT_AI_PROVIDER` | `local` | Which provider to use when none is specified (`local` or `gemini`) |
| `LANGSMITH_TRACING` | `false` | Set to `true` to enable LangSmith tracing |
| `LANGSMITH_API_KEY` | _(empty)_ | LangSmith API key — get one at smith.langchain.com |
| `LANGSMITH_PROJECT` | `devtalk-ai-local` | Project name shown in LangSmith dashboard |
| `LANGSMITH_ENDPOINT` | `https://api.smith.langchain.com` | LangSmith ingest endpoint |
| `ENABLE_PERSISTENCE` | `false` | Set to `true` to save chats to Supabase |
| `SUPABASE_URL` | _(empty)_ | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | _(empty)_ | Service role key — **backend only, never expose** |
| `DEV_USER_ID` | `dev-user` | User ID used for all chats (until auth is added) |
| `GEMINI_EMBEDDING_MODEL` | `models/text-embedding-004` | Gemini embedding model — 768 dims, within pgvector index limits |
| `ENABLE_VECTOR_RAG` | `false` | Set to `true` to use pgvector semantic search |
| `RAG_TOP_K` | `4` | Maximum number of chunks to retrieve per query |
| `RAG_SIMILARITY_THRESHOLD` | `0.5` | Minimum cosine similarity for vector search results |
| `ENABLE_NATIVE_TOOL_CALLING` | `false` | Set to `true` to let Gemini decide which tools to call (requires `GEMINI_API_KEY`) |
| `ENABLE_RATE_LIMITING` | `false` | Set to `true` to enforce per-user daily limits (requires `ENABLE_PERSISTENCE=true`) |
| `DAILY_MESSAGE_LIMIT` | `100` | Max chat messages per user per day |
| `DAILY_TOKEN_LIMIT` | `200000` | Max total tokens per user per day |
| `DAILY_COST_LIMIT` | `1.00` | Max estimated spend (USD) per user per day |
| `MAX_FILE_UPLOADS_PER_DAY` | `20` | Max file uploads per user per day |
| `MAX_REPO_IMPORTS_PER_DAY` | `5` | Max folder/repo import operations per user per day |
| `MAX_REPO_FILES_PER_IMPORT` | `50` | Max files per single repo index (passed to MCP layer) |

When `GEMINI_API_KEY` is not set the backend defaults to the local echo simulator.  
When `ENABLE_PERSISTENCE` is `false` the app runs with no database at all.

## LangSmith Tracing (optional)

LangSmith traces every LangChain and LangGraph call, letting you inspect inputs, outputs, token counts, and latency for each step.

**To enable locally:**

1. Sign up at [smith.langchain.com](https://smith.langchain.com) and copy your API key.
2. In `backend/.env` set:
   ```
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=<your-key>
   LANGSMITH_PROJECT=devtalk-ai-local
   ```
3. Restart the backend. Traces appear in the LangSmith dashboard under the project name.

**Without these vars the app behaves identically** — tracing is silently skipped.

You can verify the tracing status without exposing any key:
```
GET /observability/status
```
```json
{"langsmith": {"enabled": true, "project": "devtalk-ai-local"}}
```

## Supabase Persistence (optional)

Chat history is saved to Supabase Postgres when `ENABLE_PERSISTENCE=true`.

### Set up a Supabase project

1. Create a free project at [supabase.com](https://supabase.com).
2. Go to **Project Settings → API** and copy:
   - **Project URL** → `SUPABASE_URL`
   - **service_role** key (under "Project API keys") → `SUPABASE_SERVICE_ROLE_KEY`

### Run the migration

Open the **SQL Editor** in your Supabase dashboard, paste the contents of `migrations/001_create_chat_tables.sql`, and click **Run**.

This creates the `chats` and `messages` tables with the correct indexes.

### Enable persistence locally

In `backend/.env` set:
```
ENABLE_PERSISTENCE=true
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<your-service-role-key>
DEV_USER_ID=dev-user
```

Restart the backend. Every chat message is now saved to Supabase and can be retrieved via:
```
GET /api/chats                          → list of chats
GET /api/chats/{chat_id}/messages       → messages for a chat
```

**Without these vars the app behaves identically** — persistence is silently skipped.

> ⚠️ **Never commit `backend/.env`** — it contains the service role key which bypasses Row Level Security.  
> Only `.env.example` (with placeholder values) is committed.  
> `SUPABASE_SERVICE_ROLE_KEY` must **never** appear in frontend code or `NEXT_PUBLIC_*` variables.

## RAG v1 — Keyword Retrieval (default)

When a file is uploaded with persistence enabled, the backend splits its text into overlapping character-based chunks (default: 1200 chars, 200-char overlap) and stores them in the `file_chunks` table.

**Why chunking instead of sending the whole file?**  
LLMs have finite context windows. Sending a 500-line file for every message wastes tokens and increases cost. Chunking lets us send only the parts most relevant to the current question.

**How retrieval works (RAG v1)**  
On each chat message with a `file_id`:
1. All chunks for that file are loaded from Postgres.
2. Each chunk is scored by keyword overlap with the user's message (fraction of unique query words found in the chunk; words ≤ 2 chars are ignored as noise).
3. The top `RAG_TOP_K` scoring chunks are selected. If nothing scores > 0, the first N chunks are returned as a fallback.
4. Selected chunks are formatted into a prompt block and sent to the LLM instead of the full file content.

The streaming finish event includes a `rag` field when RAG was used:
```json
{"type": "finish", "rag": {"used": true, "mode": "keyword", "top_k": 4, "chunk_count": 4}, ...}
```

**Limitations**  
Keyword overlap misses synonyms and semantics. RAG v2 (vector retrieval) addresses this.

### Run migration 003

After running migrations 001 and 002, run `migrations/003_create_file_chunks_table.sql` in the Supabase SQL editor. It creates the `file_chunks` table with cascade-delete from `uploaded_files`.

---

## RAG v2 — Vector Retrieval with Gemini Embeddings (optional)

RAG v2 adds semantic search using pgvector cosine similarity. When enabled, each chunk is embedded at upload time and queries are embedded at search time, so "what does this function return?" matches "the return value is X" even without shared keywords.

RAG v1 keyword retrieval remains active and is always used as a fallback if vector search fails or returns no results above the similarity threshold.

### How it works

**Upload:**
1. Text is chunked (same as RAG v1).
2. Each chunk is embedded using `GoogleGenerativeAIEmbeddings` from LangChain with the configured Gemini model (default: `models/text-embedding-004`, 768 dimensions).
3. Embeddings are stored in the `embedding` column of `file_chunks` alongside the chunk text.

**Chat:**
1. The user's message is embedded using the same model.
2. The Supabase `match_file_chunks` SQL function finds chunks with the highest cosine similarity to the query embedding, filtered by `user_id` and optionally `file_id`.
3. If vector search returns results, `mode: "vector"` is set in `rag_info`.
4. If vector search fails or returns nothing above the threshold, keyword retrieval is used and `mode: "keyword"` is set.

The finish event now always includes `mode`:
```json
{"type": "finish", "rag": {"used": true, "mode": "vector", "top_k": 4, "chunk_count": 4}, ...}
```

**Embedding safety:**
- The `GEMINI_API_KEY` is never logged or exposed.
- Embedding vectors are never returned from any API endpoint — only `has_embedding: true/false` and `embedding_model` are surfaced.
- If embedding generation fails during upload, chunks are saved without embeddings and the upload succeeds. The file falls back to keyword RAG at query time.

### Enable RAG v2

**Step 1 — Run migration 004**

In the Supabase SQL editor, run `migrations/004_add_pgvector_embeddings.sql`. This:
- Enables the `vector` extension (pgvector)
- Adds `embedding vector(3072)`, `embedding_model`, `embedding_created_at` columns to `file_chunks`
- Creates an HNSW index for approximate nearest-neighbor search
- Creates the `match_file_chunks` SQL function

**Step 2 — Set env vars**

In `backend/.env`:
```
ENABLE_VECTOR_RAG=true
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_EMBEDDING_MODEL=models/text-embedding-004
RAG_TOP_K=4
RAG_SIMILARITY_THRESHOLD=0.5
```

> ⚠️ Generating embeddings consumes Gemini API quota. Each uploaded file makes one API call per chunk. A 10 KB file produces roughly 9–10 chunks.

**Step 3 — Re-upload files**

Files uploaded before enabling RAG v2 don't have embeddings. Re-upload them to generate embeddings, or they will continue to use keyword RAG as a fallback.

### Without RAG v2

If `ENABLE_VECTOR_RAG=false` (the default), the app runs exactly as before:
- No Gemini embedding calls are made during upload
- Chat uses keyword retrieval only
- Migration 004 is not required

---

## GitHub Repository Context (optional)

GitHub Repository Context lets users browse a GitHub repository directly in the chat UI, select source files, and import them into the same file/chunk/RAG pipeline used by regular file upload.

### How it works

1. The user enters a GitHub Personal Access Token (PAT) in the UI.
2. The frontend calls `POST /api/github/repos` to list accessible repositories.
3. After selecting a repo, `POST /api/github/tree` loads the file tree for any path.
4. The user clicks **Import** on a supported file. `POST /api/github/import-file` fetches the raw content from the GitHub API, processes it (chunking, optional embedding), and stores it exactly like an uploaded file.
5. The returned `file_id` is used in subsequent chat messages for RAG retrieval — same flow as regular file upload.

### PAT requirements

The PAT needs **read access to repository contents** (`repo:public_repo` for public repos, `repo` for private repos).

- The PAT is sent in the POST body and used immediately to call GitHub's API.
- It is **never logged**, **never stored in Supabase**, and **never persisted** anywhere.
- Each GitHub API call in `github_client.py` passes the token in the `Authorization: Bearer` header; it is not referenced elsewhere in the backend.

### Supported file types

`.txt`, `.md`, `.py`, `.js`, `.ts`, `.tsx`, `.jsx`, `.json`, `.csv`, `.yaml`, `.yml`, `.html`, `.css`, `.scss`, `.sql`, `.sh`, `.dockerfile`, `Dockerfile`, `.toml`, `.ini`, `.env.example`

Files larger than 1 MB and binary files are skipped automatically.

### Run migrations 005 and 006

GitHub import requires the source metadata columns and indexes:

1. Run `migrations/005_add_file_source_metadata.sql` — adds `source`, `source_owner`, `source_repo`, `source_branch`, `source_path`, `source_url` columns to `uploaded_files`.
2. Run `migrations/006_add_github_import_metadata_indexes.sql` — adds an index on `(chat_id, source)` for efficient GitHub-file lookup at chat time.

Both migrations use `IF NOT EXISTS` and are safe to re-run.

**Regular file upload works without these migrations.** They are only required when using GitHub import + persistence together.

### Without GitHub context

If no PAT is provided, the GitHub panel in the UI remains hidden and all existing behaviour is unchanged. No GitHub API calls are ever made unless the user explicitly connects.

---

## GitHub MCP Advanced Repo Context

The MCP advanced repo context layer extends single-file import to folder import and full repository indexing, and exposes a generic MCP-style tool dispatch endpoint.

> **This is an internal MCP-style layer, not an external MCP server.** The design mirrors real MCP tool call shapes so the implementation can be wrapped by a real MCP server later without rewriting business logic.

### Module structure

```
app/services/mcp/
  __init__.py
  types.py          # TypedDicts: GitHubRepository, GitHubImportResult, GitHubMCPToolResult, ...
  github_mcp.py     # MCP-style tool functions + dispatch_mcp_tool()
```

The MCP layer sits above:
- `github_client.py` — raw GitHub REST API calls
- `github_service.py` — extension filtering, single-file fetch, tree formatting

### Import modes

| Mode | Route | UI | Limit |
|------|-------|-----|-------|
| Single file | `POST /api/github/import-file` | Import button per file | 1 file |
| Folder import | `POST /api/github/import-folder` | Import folder button | 25 files (configurable) |
| Repo index | `POST /api/github/index-repo` | Index repo button | 50 files (configurable) |
| MCP dispatch | `POST /api/github/mcp/tool` | Programmatic | per-tool limit |

**Folder import** recursively walks the directory tree using BFS, skipping ignored folders and unsupported extensions, then imports up to `max_files` files through the same file/chunk/embedding pipeline as regular upload.

**Repo indexing** is folder import starting from the repository root with a higher default limit (50 files).

### Ignored folders

These are always skipped during recursive walks:
`node_modules`, `.git`, `.next`, `dist`, `build`, `coverage`, `.venv`, `venv`, `__pycache__`, `.pytest_cache`

### Import summary

Folder import and repo index return a summary:
```json
{
  "imported_count": 10,
  "skipped_count": 3,
  "files": [{"file_id": "...", "filename": "main.py", "path": "src/main.py", "chunk_count": 4}],
  "skipped": [{"path": "logo.png", "reason": "unsupported_type"}]
}
```

Skip reasons: `unsupported_type`, `too_large`, `ignored_folder`, `binary`.

### Generic MCP tool endpoint

```
POST /api/github/mcp/tool
{
  "tool_name": "github_list_repositories",
  "token": "ghp_...",
  "args": {"per_page": 30}
}
```

Available tool names: `github_list_repositories`, `github_get_tree`, `github_import_file`, `github_import_folder`, `github_index_repository`.

The response never echoes the token back. Unknown tool names return HTTP 400.

### PAT handling

- The PAT is accepted in the POST body and used immediately to call GitHub's API.
- It is **never logged**, **never stored in Supabase**, and **never persisted** anywhere.
- Chat requests never require a PAT — retrieval uses persisted chunks only.

### LangGraph integration

Once GitHub files are imported, the LangGraph tool router detects GitHub-related keywords in chat messages and automatically:
1. Calls `list_github_files_for_chat_tool` to enumerate repos (no PAT needed).
2. Calls `retrieve_context_tool` to fetch relevant chunks from the imported files.
3. Injects `github_context` into the response:

```json
{
  "github_context": {
    "used": true,
    "file_count": 12,
    "repo_names": ["alice/myrepo"],
    "mode": "imported_files"
  }
}
```

Additional LangGraph tools available in `services/tools/github_tools.py`:
- `list_github_files_for_chat_tool` — lists GitHub-imported files for a chat
- `github_repo_summary_tool` — prose summary of imported repos
- `retrieve_github_repo_context_tool` — retrieval restricted to GitHub-imported files only
- `get_github_file_metadata_tool` — source metadata for a single imported file

---

## LangGraph Tool / Function Calling

The LangGraph chat workflow now includes a deterministic tool-calling layer that runs before every LLM call. This allows the graph to retrieve relevant context from the database without the LLM having to ask for it.

### Graph flow

```
START → validate_input → load_context → decide_tools → execute_tools → call_provider → build_response → END
                ↓ (invalid input)
           build_response → END
```

### How tool routing works

`decide_tools` calls `app/services/tools/tool_router.py::decide_required_tools`, which is **deterministic** — it looks at the request fields, not the LLM:

| Condition | Tools selected |
|-----------|---------------|
| `file_id` present | `retrieve_context_tool` |
| `chat_id` present + message contains context keywords (file, code, function, …) | `list_chat_files_tool` → `retrieve_context_tool` |
| Neither | none (plain chat) |

This is intentionally not LLM-driven tool selection. The rules are predictable, testable, and have zero additional latency from a model call.

### Tool layer

All tools live in `app/services/tools/`:

| File | Tools |
|------|-------|
| `rag_tools.py` | `retrieve_context_tool` — fetches relevant chunks (vector or keyword) |
| `file_tools.py` | `list_chat_files_tool`, `get_file_metadata_tool` |
| `github_tools.py` | `get_github_file_metadata_tool` — returns GitHub source metadata for imported files |
| `base.py` | `ToolResult` TypedDict, `make_error` helper |
| `tool_router.py` | `decide_required_tools` — deterministic router |

Tools return a `ToolResult` TypedDict:
```python
{
    "tool_name": str,
    "success": bool,
    "content": str | None,      # formatted context for the LLM
    "metadata": dict,           # sources, chunk count, etc.
    "error": str | None,
}
```

### Context injection priority

`call_provider` injects context in this order:
1. `retrieved_context` (set by `execute_tools`) — prepended as a `system` message.
2. `file_context` (raw content from the request body) — wrapped in a standard file-context system prompt.
3. No context — plain chat.

A tool failure is logged and recorded in `tool_results` but **never crashes the request**. The LLM call proceeds without retrieved context.

### Sources in the response

When `retrieve_context_tool` succeeds, the non-streaming response includes:
```json
{
  "sources": [
    {"file_id": "...", "filename": "foo.py", "chunk_index": 2, "similarity": 0.91, "preview": "def hello():..."}
  ],
  "rag": {"used": true, "mode": "vector", "chunk_count": 3}
}
```

The streaming finish event includes the same fields:
```json
{"type": "finish", "rag": {...}, "sources": [...], "chat_id": "...", "usage": {...}}
```

The frontend renders a "Sources" panel under each assistant message that used RAG, showing filename, chunk index, similarity score (vector mode only), and a content preview.

### `ChatState` fields

```python
# Deterministic tool calling
file_id: str | None           # triggers retrieve_context_tool
user_id: str                  # used for DB queries inside tools
chat_id_for_rag: str | None   # triggers cross-file chat retrieval
rag_top_k: int                # number of chunks to retrieve (default 4)
tool_calls: list[dict]        # tool specs from decide_tools
tool_results: list[dict]      # outcomes from execute_tools
retrieved_context: str | None # formatted context to inject
sources: list[dict]           # chunk attribution for the client
rag_metadata: dict | None     # {"used": True, "mode": ..., "chunk_count": N}
# Native model tool calling
model_tool_calls: list[dict]    # tool call specs from model's first-pass response
model_tool_results: list[dict]  # {"name": str, "call_id": str, "content": str}
tools_called_by_model: list[str] # names of tools the model actually invoked
native_tool_calling_used: bool   # True when the native path ran
```

---

## Native Model Tool Calling (`ENABLE_NATIVE_TOOL_CALLING`)

> **Status:** disabled by default. Requires `GEMINI_API_KEY` and `provider="gemini"` in requests.

### What it is

When `ENABLE_NATIVE_TOOL_CALLING=true`, Gemini uses LangChain's function-calling API to decide — by reading the conversation — which of the five available tools to call, and with what arguments. The backend executes only the requested tools and returns their results to the model for a grounded final response.

This contrasts with the default **deterministic tool routing** where the backend decides which tools to call based on fixed keyword rules, without any model involvement.

### Deterministic routing vs native tool calling

| | Deterministic routing (default) | Native model tool calling |
|---|---|---|
| **Who decides** | Backend keyword rules in `tool_router.py` | The Gemini model |
| **Latency** | One LLM call | Two LLM calls (+ tool execution) |
| **Flexibility** | Fixed rules — always predictable | Model picks the right tool for context |
| **Fallback** | N/A — always runs | Falls back to deterministic routing on failure |
| **Requires API key** | Only for Gemini responses | Yes, for both passes |
| **Config flag** | Always on (no flag) | `ENABLE_NATIVE_TOOL_CALLING=true` |

### How it works (non-streaming)

```
START → validate_input → load_context
                              ↓ (ENABLE_NATIVE_TOOL_CALLING=true)
                    call_model_with_tools          ← first pass: Gemini + tools bound
                         ↓               ↓
              model called tools?      model replied directly
                    ↓                          ↓
        execute_model_tool_calls        build_response → END
                    ↓
        tool_result_to_model           ← second pass: Gemini reads tool results
                    ↓
            build_response → END

              (ENABLE_NATIVE_TOOL_CALLING=false or fallback)
                              ↓
                         decide_tools               ← keyword routing
                              ↓
                         execute_tools
                              ↓
                         call_provider
                              ↓
                         build_response → END
```

### How it works (streaming)

Streaming uses `stream_chat_response_with_native_tools()` — a two-phase async generator:

1. **Phase 1 (non-streaming):** Calls Gemini with all five tools bound. If the model requests tool calls, executes them and collects results.
2. **Phase 2 (streaming):** Calls Gemini again with the original messages + `AIMessage(tool_calls=...)` + `ToolMessage(...)` per result, streaming the final response.

On any phase-1 failure, falls back to `stream_chat_response()` (regular streaming, no tools).

### Available tools

All five tools are always offered to the model. They are defined in `app/services/tools/langchain_tools.py` as `StructuredTool` instances built via `build_langchain_tools()`. Each tool captures the request context (user_id, file_id, chat_id, rag_top_k) via closure — no global state.

| Tool name | Description |
|-----------|-------------|
| `retrieve_context` | Retrieve relevant document chunks for a query (vector or keyword RAG) |
| `list_chat_files` | List files uploaded in the current chat session |
| `get_file_metadata` | Get metadata (name, size, line count) for a specific file by ID |
| `list_github_files_for_chat` | List GitHub-imported files in the current chat session |
| `retrieve_github_repo_context` | Retrieve relevant code from GitHub-imported repositories |

**Safety guarantees:**
- Only names in `_ALLOWED_TOOL_NAMES` are ever executed — unknown tool names are rejected with a safe error string.
- Tools never return secrets, raw embeddings, or full file content (metadata only, or chunked excerpts).
- Tool failures are captured as error strings; the model receives the error message and the request never crashes.

### Response fields added by native tool calling

**Non-streaming** (`POST /api/chat`):
```json
{
  "tools_used": ["retrieve_context", "list_chat_files"],
  "rag": {"used": true, "mode": "native_tool_calling", "chunk_count": 0}
}
```

**Streaming finish event** (`POST /api/chat/stream`):
```json
{"type": "finish", "usage": {...}, "tools_used": ["retrieve_context"]}
```

The frontend renders `Tools used: retrieve_context` under the assistant message when `tools_used` is non-empty.

### Enable native tool calling

In `backend/.env`:
```
ENABLE_NATIVE_TOOL_CALLING=true
GEMINI_API_KEY=your-gemini-api-key-here
```

Then send requests with `"provider": "gemini"`. The local echo provider has no tool-calling capability and will use regular streaming automatically.

### Without native tool calling

With `ENABLE_NATIVE_TOOL_CALLING=false` (the default), the graph runs the deterministic routing path. Behaviour is identical to before this feature was added — no extra LLM calls, no LangChain tool binding.

---

## Rate Limiting and Budget Controls

Usage limits protect the backend from excessive spend or abuse. They are **disabled by default** and require `ENABLE_PERSISTENCE=true` to function (limits are tracked in Supabase).

> All limits are currently per `DEV_USER_ID` until authentication is added.

### How it works

1. **Before each chat request** the backend checks two things:
   - Has the user sent too many messages today? (`rate_limit_events` table)
   - Has the user exceeded daily token or cost limits? (`usage_logs` table)
2. If either check fails, the backend returns HTTP **429** with a structured body:
   ```json
   {
     "detail": {
       "error": "rate_limit_exceeded",
       "limit_type": "daily_messages",
       "message": "Daily message limit of 100 exceeded"
     }
   }
   ```
3. After the chat completes, usage (tokens, cost, provider, model, RAG mode) is logged to `usage_logs`. A logging failure never fails the chat.

The same pattern applies to file uploads (`daily_file_uploads`) and repo imports (`daily_repo_imports`).

### Enable rate limiting locally

In `backend/.env`:
```
ENABLE_RATE_LIMITING=true
ENABLE_PERSISTENCE=true          # required — limits are stored in Supabase
DAILY_MESSAGE_LIMIT=100
DAILY_TOKEN_LIMIT=200000
DAILY_COST_LIMIT=1.00
MAX_FILE_UPLOADS_PER_DAY=20
MAX_REPO_IMPORTS_PER_DAY=5
```

Run migration `007_create_rate_limit_and_usage_tables.sql` in the Supabase SQL editor first.

### Usage summary endpoint

```
GET /api/usage/summary
```
```json
{
  "user_id": "dev-user",
  "today": {"messages": 3, "total_tokens": 1500, "estimated_cost": 0.0002},
  "limits": {"daily_message_limit": 100, "daily_token_limit": 200000, "daily_cost_limit": 1.0},
  "rate_limiting_enabled": true
}
```

The frontend sidebar fetches this on load and shows a compact usage card with amber warnings at 80% of any limit.

### Without Supabase

With `ENABLE_PERSISTENCE=false` (default):
- All rate limit checks pass immediately (no DB calls).
- Usage is not logged.
- `/api/usage/summary` returns zero counts and the configured limit values.

## Evaluation Framework

The `app/evals/` package provides repeatable, offline-safe quality checks for RAG and agent behaviour.

### Directory layout

```
app/evals/
├── __init__.py
├── evaluators.py       # four evaluator functions
├── run_eval.py         # CLI runner
└── cases/
    └── rag_basic.json  # bundled starter cases
```

### Run evals

```bash
cd backend

# All cases, local echo provider (smoke tests only)
python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json

# Smoke cases only (filter by tag)
python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json --tags smoke

# Quality evals with Gemini (requires GEMINI_API_KEY)
python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json --provider gemini
```

### Evaluators

| Evaluator | Runs when | Passes when |
|-----------|-----------|-------------|
| `no_empty_answer` | Always | Answer is non-empty |
| `answer_contains_expected` | Case has `expected_answer_contains` | All listed strings found in answer (case-insensitive) |
| `response_has_sources` | Case has `expected_source_contains` key | At least one source returned |
| `source_contains_expected` | Case has non-empty `expected_source_contains` | All listed strings found in `filename` or `preview` of returned sources |

Evaluators **skip** (pass with "skipped" reason) when the case has no expectation for that dimension, so offline/smoke runs don't fail quality checks.

### Case file format

```json
[
  {
    "id": "unique_case_id",
    "question": "What is the project name?",
    "file_context": {
      "filename": "info.txt",
      "content": "This is Devtalk AI."
    },
    "expected_answer_contains": ["Devtalk AI"],
    "expected_source_contains": ["info.txt"],
    "tags": ["rag", "file", "requires-gemini"]
  }
]
```

| Field | Required | Description |
|-------|----------|-------------|
| `id` | Yes | Unique identifier — used in output and LangSmith run names |
| `question` | Yes | The user message sent to the graph |
| `file_context` | No | Raw file content injected as a system message; no Supabase needed |
| `expected_answer_contains` | No | Strings that must appear in the answer (case-insensitive) |
| `expected_source_contains` | No | Strings that must appear in returned source `filename` or `preview` |
| `tags` | No | Labels for `--tags` filtering (e.g. `smoke`, `requires-gemini`) |

Use `file_context` to test reasoning against a document without Supabase. Cases tagged `requires-supabase` need ingested files in the DB for source evaluators to pass.

### Adding new eval cases

1. Add a JSON object to an existing file or create `app/evals/cases/<name>.json`.
2. Run it: `python -m app.evals.run_eval --case-file app/evals/cases/<name>.json`.
3. Commit the case file alongside any code change so regressions are caught automatically.

### LangSmith logging

When `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` are set, every eval case run is logged to LangSmith as a traced `chain` run in the configured project, with tag and pass/fail metadata attached.

### How eval cases help with RAG regression testing

| Without evals | With evals |
|---------------|------------|
| Manual spot-checking after each change | Automated pass/fail for every case |
| Edge cases forgotten between sessions | Cases are committed to the repo |
| Hard to compare providers | `--provider` flag lets you diff local vs gemini |
| No visibility into quality over time | Every run logged as a LangSmith trace |

---

## Lint & Type Check

```bash
ruff check .
mypy app/
```

## Planned Environment Variables (future milestones)

| Variable | Description |
|----------|-------------|
| `SUPABASE_JWT_SECRET` | Validates Supabase-issued JWTs (needed when auth is added) |
| `ANTHROPIC_API_KEY` | Anthropic Claude API key |
