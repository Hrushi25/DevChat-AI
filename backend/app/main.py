from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.chat import router as chat_router
from app.api.routes.chats import router as chats_router
from app.api.routes.files import router as files_router
from app.api.routes.github import router as github_router
from app.api.routes.health import router as health_router
from app.api.routes.observability import router as observability_router
from app.api.routes.usage import router as usage_router
from app.core.config import settings
from app.services.observability.langsmith import configure_langsmith

configure_langsmith()

app = FastAPI(
    title="Devtalk AI Backend",
    version="0.1.0",
)


def _allowed_origins() -> list[str]:
    if settings.ALLOWED_ORIGINS.strip():
        return [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]
    return [settings.FRONTEND_URL]


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(chat_router)
app.include_router(chats_router)
app.include_router(files_router)
app.include_router(github_router)
app.include_router(observability_router)
app.include_router(usage_router)
