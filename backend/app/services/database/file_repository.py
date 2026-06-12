import asyncio
from typing import Any

from app.services.database.supabase_client import get_supabase_client


def _client():
    c = get_supabase_client()
    if c is None:
        raise RuntimeError(
            "Supabase client not initialised — check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY"
        )
    return c


async def save_uploaded_file(
    user_id: str,
    filename: str,
    content_type: str,
    size_bytes: int,
    line_count: int,
    char_count: int,
    content: str,
    preview: str,
    chat_id: str | None = None,
    source: str | None = None,
    source_owner: str | None = None,
    source_repo: str | None = None,
    source_branch: str | None = None,
    source_path: str | None = None,
    source_url: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "user_id": user_id,
        "filename": filename,
        "content_type": content_type,
        "size_bytes": size_bytes,
        "line_count": line_count,
        "char_count": char_count,
        "content": content,
        "preview": preview,
    }
    if chat_id:
        row["chat_id"] = chat_id
    # Source metadata is only sent when present — requires migration 005.
    # Omitting these fields for regular uploads keeps migration 005 optional.
    if source is not None:
        row["source"] = source
    if source_owner is not None:
        row["source_owner"] = source_owner
    if source_repo is not None:
        row["source_repo"] = source_repo
    if source_branch is not None:
        row["source_branch"] = source_branch
    if source_path is not None:
        row["source_path"] = source_path
    if source_url is not None:
        row["source_url"] = source_url
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files").insert(row).execute()
    )
    return result.data[0]


async def get_uploaded_file(file_id: str, user_id: str) -> dict[str, Any] | None:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files")
        .select("*")
        .eq("id", file_id)
        .eq("user_id", user_id)
        .maybe_single()
        .execute()
    )
    return result.data


async def list_uploaded_files_for_chat(
    chat_id: str, user_id: str
) -> list[dict[str, Any]]:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files")
        .select("id, filename, size_bytes, line_count, char_count, preview, created_at")
        .eq("chat_id", chat_id)
        .eq("user_id", user_id)
        .order("created_at", desc=False)
        .execute()
    )
    return result.data


async def list_github_files_for_chat(
    chat_id: str, user_id: str
) -> list[dict[str, Any]]:
    """Return GitHub-imported files attached to a chat session."""
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files")
        .select(
            "id, filename, size_bytes, line_count, "
            "source_owner, source_repo, source_branch, source_path, source_url, created_at"
        )
        .eq("chat_id", chat_id)
        .eq("user_id", user_id)
        .eq("source", "github")
        .order("created_at", desc=False)
        .execute()
    )
    return result.data


async def delete_file(file_id: str, user_id: str) -> bool:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files")
        .delete()
        .eq("id", file_id)
        .eq("user_id", user_id)
        .execute()
    )
    return bool(result.data)


async def attach_file_to_chat(
    file_id: str, chat_id: str, user_id: str
) -> dict[str, Any] | None:
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("uploaded_files")
        .update({"chat_id": chat_id})
        .eq("id", file_id)
        .eq("user_id", user_id)
        .execute()
    )
    return result.data[0] if result.data else None
