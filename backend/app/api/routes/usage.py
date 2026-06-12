from typing import Any

from fastapi import APIRouter

from app.core.config import settings
from app.services.limits.budget_tracker import get_daily_usage_summary

router = APIRouter(prefix="/api")


@router.get("/usage/summary")
async def usage_summary() -> dict[str, Any]:
    today = await get_daily_usage_summary(settings.DEV_USER_ID)
    return {
        "user_id": settings.DEV_USER_ID,
        "today": today,
        "limits": {
            "daily_message_limit": settings.DAILY_MESSAGE_LIMIT,
            "daily_token_limit": settings.DAILY_TOKEN_LIMIT,
            "daily_cost_limit": float(settings.DAILY_COST_LIMIT),
        },
        "rate_limiting_enabled": settings.ENABLE_RATE_LIMITING,
    }
