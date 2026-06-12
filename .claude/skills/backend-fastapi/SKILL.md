# Skill: Backend — FastAPI + Python

Reference guide for building the Devtalk AI backend. Read this before implementing any backend feature.

## Application Structure

```
backend/app/
├── main.py           # App factory — CORS, routers, lifespan
├── config.py         # Settings via pydantic-settings
├── api/
│   ├── deps.py       # Shared dependencies (get_current_user, get_db)
│   ├── chats.py      # /api/chats router
│   └── messages.py   # /api/chats/{id}/messages router
├── services/
│   ├── chat.py       # Chat business logic
│   └── message.py    # Message + history logic
├── agent/
│   ├── graph.py      # LangGraph definition
│   └── nodes.py      # Graph node functions
└── db/
    ├── client.py     # Supabase singleton
    └── models.py     # Pydantic DB models
```

## App Factory

```python
# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from app.config import settings
from app.api import chats, messages

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    yield
    # shutdown

app = FastAPI(title="Devtalk AI", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,  # never ["*"] in production
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(chats.router, prefix="/api/chats", tags=["chats"])
app.include_router(messages.router, prefix="/api/chats", tags=["messages"])
```

## Settings (pydantic-settings)

```python
# app/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyHttpUrl

class Settings(BaseSettings):
    supabase_url: AnyHttpUrl
    supabase_service_role_key: str
    supabase_jwt_secret: str
    anthropic_api_key: str
    langchain_api_key: str
    langchain_project: str
    langchain_tracing_v2: bool = True
    llm_model: str = "claude-sonnet-4-6"
    chat_history_limit: int = 20
    allowed_origins: list[str] = ["http://localhost:3000"]
    app_env: str = "development"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

settings = Settings()
```

Never access `os.environ` directly. Always use `settings.*`.

## Authentication Dependency

```python
# app/api/deps.py
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import settings
from app.db.models import AuthUser

bearer = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
) -> AuthUser:
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    return AuthUser(id=payload["sub"], email=payload.get("email", ""))
```

**Every route must use this dependency.** No exceptions for user-facing endpoints.

## Route Patterns

```python
# app/api/chats.py
from fastapi import APIRouter, Depends, HTTPException, status
from app.api.deps import get_current_user
from app.db.models import AuthUser, Chat, CreateChatRequest
from app.services.chat import ChatService

router = APIRouter()

@router.get("/", response_model=list[Chat])
async def list_chats(current_user: AuthUser = Depends(get_current_user)) -> list[Chat]:
    return await ChatService.list_for_user(current_user.id)

@router.post("/", response_model=Chat, status_code=status.HTTP_201_CREATED)
async def create_chat(
    body: CreateChatRequest,
    current_user: AuthUser = Depends(get_current_user),
) -> Chat:
    return await ChatService.create(user_id=current_user.id, title=body.title)

@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(
    chat_id: str,
    current_user: AuthUser = Depends(get_current_user),
) -> None:
    await ChatService.delete(chat_id=chat_id, user_id=current_user.id)
```

Route handlers are thin: validate → call service → return. No business logic in routes.

## Streaming Endpoint

```python
# app/api/messages.py
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from app.api.deps import get_current_user
from app.db.models import AuthUser, SendMessageRequest
from app.agent.graph import run_agent_stream

router = APIRouter()

@router.post("/{chat_id}/messages")
async def send_message(
    chat_id: str,
    body: SendMessageRequest,
    current_user: AuthUser = Depends(get_current_user),
) -> StreamingResponse:
    return StreamingResponse(
        run_agent_stream(
            chat_id=chat_id,
            user_id=current_user.id,
            user_message=body.content,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering
        },
    )
```

The generator `run_agent_stream` must yield SSE-formatted strings:

```python
async def run_agent_stream(chat_id, user_id, user_message):
    async for token in agent.astream({"message": user_message, "chat_id": chat_id}):
        yield f"data: {token}\n\n"
    yield "data: [DONE]\n\n"
```

## Service Layer

```python
# app/services/chat.py
from app.db.client import get_supabase
from app.db.models import Chat

class ChatService:
    @staticmethod
    async def list_for_user(user_id: str) -> list[Chat]:
        client = get_supabase()
        result = client.table("chats").select("*").eq("user_id", user_id).order("created_at", desc=True).execute()
        return [Chat(**row) for row in result.data]

    @staticmethod
    async def create(user_id: str, title: str) -> Chat:
        client = get_supabase()
        result = client.table("chats").insert({"user_id": user_id, "title": title}).execute()
        return Chat(**result.data[0])

    @staticmethod
    async def delete(chat_id: str, user_id: str) -> None:
        client = get_supabase()
        # fetch first to verify ownership — don't rely solely on RLS for 403 vs 404
        existing = client.table("chats").select("id").eq("id", chat_id).eq("user_id", user_id).execute()
        if not existing.data:
            raise HTTPException(status_code=404, detail="Chat not found")
        client.table("chats").delete().eq("id", chat_id).execute()
```

## Pydantic Models

```python
# app/db/models.py
from pydantic import BaseModel, UUID4
from datetime import datetime

class AuthUser(BaseModel):
    id: str
    email: str

class Chat(BaseModel):
    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime

class CreateChatRequest(BaseModel):
    title: str

class Message(BaseModel):
    id: str
    chat_id: str
    role: str  # "user" | "assistant"
    content: str
    created_at: datetime

class SendMessageRequest(BaseModel):
    content: str
```

## Supabase Client

```python
# app/db/client.py
from supabase import create_client, Client
from app.config import settings
import functools

@functools.lru_cache(maxsize=1)
def get_supabase() -> Client:
    return create_client(str(settings.supabase_url), settings.supabase_service_role_key)
```

The service role key bypasses RLS — use only in the service layer for backend-initiated writes. RLS in Supabase is the second line of defence; always enforce user_id in service queries.

## Error Handling

```python
# Consistent error responses
from fastapi import HTTPException

# Not found + wrong user → 404 (don't leak resource existence)
raise HTTPException(status_code=404, detail="Chat not found")

# Authenticated but wrong permissions
raise HTTPException(status_code=403, detail="Access denied")

# Bad input
raise HTTPException(status_code=422, detail="Title cannot be empty")
```

Never return raw exception messages that include stack traces or internal details.

## Quality Gates

```bash
ruff check .              # linting
ruff format .             # formatting
mypy app/                 # type checking
pytest -v                 # tests
```

All must pass before a PR is opened.