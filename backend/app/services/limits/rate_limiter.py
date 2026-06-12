"""
Per-user daily rate limits for chat messages, file uploads, and repo imports.

When ENABLE_RATE_LIMITING=false (default) or persistence is not enabled, all
checks pass immediately — no DB calls are made.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import settings
from app.services.database.supabase_client import get_supabase_client, is_persistence_enabled

logger = logging.getLogger(__name__)


def _today_window() -> tuple[datetime, datetime]:
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def _is_active() -> bool:
    return bool(settings.ENABLE_RATE_LIMITING and is_persistence_enabled())


async def _count_today(limit_type: str, user_id: str) -> int:
    start, _ = _today_window()
    client = get_supabase_client()
    if client is None:
        return 0
    try:
        result = await asyncio.to_thread(
            lambda: client.table("rate_limit_events")
            .select("id", count="exact")
            .eq("user_id", user_id)
            .eq("limit_type", limit_type)
            .gte("created_at", start.isoformat())
            .execute()
        )
        return result.count or 0
    except Exception as exc:
        logger.warning("Rate limit count failed for %s: %s", limit_type, exc)
        return 0


async def _insert_event(limit_type: str, user_id: str, route: str) -> None:
    start, end = _today_window()
    client = get_supabase_client()
    if client is None:
        return
    try:
        await asyncio.to_thread(
            lambda: client.table("rate_limit_events").insert({
                "user_id": user_id,
                "limit_type": limit_type,
                "route": route,
                "window_start": start.isoformat(),
                "window_end": end.isoformat(),
            }).execute()
        )
    except Exception as exc:
        logger.warning("Rate limit insert failed for %s: %s", limit_type, exc)


def _denied(limit_type: str, message: str) -> dict[str, Any]:
    return {"allowed": False, "limit_type": limit_type, "message": message}


# ── Chat messages ──────────────────────────────────────────────────────────────

async def check_chat_message_limit(user_id: str) -> dict[str, Any]:
    if not _is_active():
        return {"allowed": True}
    count = await _count_today("chat_message", user_id)
    if count >= settings.DAILY_MESSAGE_LIMIT:
        return _denied(
            "daily_messages",
            f"Daily message limit of {settings.DAILY_MESSAGE_LIMIT} exceeded",
        )
    return {"allowed": True}


async def record_chat_message(user_id: str, route: str) -> None:
    if not _is_active():
        return
    await _insert_event("chat_message", user_id, route)


# ── File uploads ───────────────────────────────────────────────────────────────

async def check_file_upload_limit(user_id: str) -> dict[str, Any]:
    if not _is_active():
        return {"allowed": True}
    count = await _count_today("file_upload", user_id)
    if count >= settings.MAX_FILE_UPLOADS_PER_DAY:
        return _denied(
            "daily_file_uploads",
            f"Daily file upload limit of {settings.MAX_FILE_UPLOADS_PER_DAY} exceeded",
        )
    return {"allowed": True}


async def record_file_upload(user_id: str) -> None:
    if not _is_active():
        return
    await _insert_event("file_upload", user_id, "/api/files/upload")


# ── Repo imports ───────────────────────────────────────────────────────────────

async def check_repo_import_limit(user_id: str) -> dict[str, Any]:
    if not _is_active():
        return {"allowed": True}
    count = await _count_today("repo_import", user_id)
    if count >= settings.MAX_REPO_IMPORTS_PER_DAY:
        return _denied(
            "daily_repo_imports",
            f"Daily repo import limit of {settings.MAX_REPO_IMPORTS_PER_DAY} exceeded",
        )
    return {"allowed": True}


async def record_repo_import(user_id: str, route: str) -> None:
    if not _is_active():
        return
    await _insert_event("repo_import", user_id, route)
