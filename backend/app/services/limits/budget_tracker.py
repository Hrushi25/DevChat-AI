"""
Usage logging and daily budget checks.

Usage is logged to usage_logs after every chat request. Budget checks run before
a request is processed. All operations are no-ops when persistence is disabled.
Chat requests never fail because usage logging fails.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from app.services.database.supabase_client import get_supabase_client, is_persistence_enabled

logger = logging.getLogger(__name__)


def _today_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _empty_summary() -> dict[str, Any]:
    return {
        "messages": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "estimated_cost": 0.0,
    }


async def log_usage(
    user_id: str,
    route: str,
    provider: str | None = None,
    model: str | None = None,
    chat_id: str | None = None,
    input_tokens: int = 0,
    output_tokens: int = 0,
    total_tokens: int = 0,
    estimated_cost: float = 0.0,
    rag_used: bool = False,
    rag_mode: str | None = None,
    tool_count: int = 0,
    duration_ms: int | None = None,
) -> None:
    if not is_persistence_enabled():
        return
    client = get_supabase_client()
    if client is None:
        return
    row: dict[str, Any] = {
        "user_id": user_id,
        "route": route,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_cost": estimated_cost,
        "rag_used": rag_used,
        "tool_count": tool_count,
    }
    if provider:
        row["provider"] = provider
    if model:
        row["model"] = model
    if chat_id:
        row["chat_id"] = chat_id
    if rag_mode:
        row["rag_mode"] = rag_mode
    if duration_ms is not None:
        row["duration_ms"] = duration_ms
    try:
        await asyncio.to_thread(
            lambda: client.table("usage_logs").insert(row).execute()
        )
    except Exception as exc:
        logger.warning("Usage logging failed: %s", exc)


async def get_daily_usage_summary(user_id: str) -> dict[str, Any]:
    if not is_persistence_enabled():
        return _empty_summary()
    client = get_supabase_client()
    if client is None:
        return _empty_summary()
    start = _today_start()
    try:
        result = await asyncio.to_thread(
            lambda: client.table("usage_logs")
            .select("input_tokens, output_tokens, total_tokens, estimated_cost")
            .eq("user_id", user_id)
            .gte("created_at", start.isoformat())
            .execute()
        )
        rows = result.data or []
        return {
            "messages": len(rows),
            "input_tokens": sum(r.get("input_tokens", 0) for r in rows),
            "output_tokens": sum(r.get("output_tokens", 0) for r in rows),
            "total_tokens": sum(r.get("total_tokens", 0) for r in rows),
            "estimated_cost": round(
                sum(float(r.get("estimated_cost") or 0) for r in rows), 6
            ),
        }
    except Exception as exc:
        logger.warning("Daily usage summary query failed: %s", exc)
        return _empty_summary()


async def check_daily_budget(user_id: str) -> dict[str, Any]:
    if not settings.ENABLE_RATE_LIMITING or not is_persistence_enabled():
        return {"allowed": True}
    summary = await get_daily_usage_summary(user_id)
    if summary["total_tokens"] >= settings.DAILY_TOKEN_LIMIT:
        return {
            "allowed": False,
            "limit_type": "daily_tokens",
            "message": f"Daily token limit of {settings.DAILY_TOKEN_LIMIT:,} exceeded",
        }
    if float(summary["estimated_cost"]) >= float(settings.DAILY_COST_LIMIT):
        return {
            "allowed": False,
            "limit_type": "daily_cost",
            "message": f"Daily cost limit of ${settings.DAILY_COST_LIMIT:.2f} exceeded",
        }
    return {"allowed": True}
