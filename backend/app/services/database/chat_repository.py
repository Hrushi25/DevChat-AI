import asyncio
from typing import Any

from app.services.database.supabase_client import get_supabase_client


def _client():
    """Return the Supabase client, raising if it is not initialised."""
    c = get_supabase_client()
    if c is None:
        raise RuntimeError(
            "Supabase client not initialised — check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY"
        )
    return c


async def create_chat(user_id: str, title: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"user_id": user_id}
    if title:
        row["title"] = title
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("chats").insert(row).execute()
    )
    return result.data[0]


async def get_chat(chat_id: str) -> dict[str, Any] | None:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("chats").select("*").eq("id", chat_id).maybe_single().execute()
    )
    return result.data


async def list_chats(user_id: str) -> list[dict[str, Any]]:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("chats")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return result.data


async def save_message(
    chat_id: str,
    role: str,
    content: str,
    usage: dict[str, Any] | None = None,
    model: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {"chat_id": chat_id, "role": role, "content": content}
    if model:
        row["model"] = model
    if provider:
        row["provider"] = provider
    if usage:
        row["input_tokens"] = usage.get("input_tokens", 0)
        row["output_tokens"] = usage.get("output_tokens", 0)
        row["total_tokens"] = usage.get("total_tokens", 0)
        row["estimated_cost"] = usage.get("estimated_cost", 0)
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("messages").insert(row).execute()
    )
    return result.data[0]


async def get_messages(chat_id: str) -> list[dict[str, Any]]:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("messages")
        .select("*")
        .eq("chat_id", chat_id)
        .order("created_at")
        .execute()
    )
    return result.data


async def rename_chat(chat_id: str, user_id: str, title: str) -> dict[str, Any] | None:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("chats")
        .update({"title": title})
        .eq("id", chat_id)
        .eq("user_id", user_id)
        .execute()
    )
    return result.data[0] if result.data else None


async def delete_chat(chat_id: str, user_id: str) -> bool:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("chats")
        .delete()
        .eq("id", chat_id)
        .eq("user_id", user_id)
        .execute()
    )
    return bool(result.data)
