from fastapi import APIRouter

from app.core.config import settings
from app.services.observability.langsmith import is_langsmith_enabled

router = APIRouter(prefix="/observability")


@router.get("/status")
async def observability_status() -> dict[str, object]:
    enabled = is_langsmith_enabled()
    return {
        "langsmith": {
            "enabled": enabled,
            "project": settings.LANGSMITH_PROJECT if enabled else None,
        }
    }
