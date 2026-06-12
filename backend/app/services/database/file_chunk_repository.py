import asyncio
from datetime import datetime, timezone
from typing import Any

from app.services.database.supabase_client import get_supabase_client


def _client():
    c = get_supabase_client()
    if c is None:
        raise RuntimeError(
            "Supabase client not initialised — check SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY"
        )
    return c


async def save_file_chunks(
    file_id: str,
    user_id: str,
    chat_id: str | None,
    chunks: list[str],
    embeddings: list[list[float]] | None = None,
    embedding_model: str | None = None,
) -> list[dict[str, Any]]:
    """Insert all chunks for a file in a single batch insert.

    If embeddings are provided, each chunk row also stores the embedding vector,
    the model name, and the timestamp at which the embedding was generated.
    Embeddings are stored as pgvector-compatible text to ensure PostgREST
    handles the cast correctly.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    rows: list[dict[str, Any]] = []

    for index, content in enumerate(chunks):
        row: dict[str, Any] = {
            "file_id": file_id,
            "user_id": user_id,
            "chunk_index": index,
            "content": content,
            "char_count": len(content),
            # Rough estimate: English text averages ~4 chars per token
            "token_estimate": len(content) // 4,
        }
        if chat_id:
            row["chat_id"] = chat_id
        if embeddings and index < len(embeddings):
            emb = embeddings[index]
            # pgvector text format: "[v1,v2,...,vn]"
            row["embedding"] = f"[{','.join(str(v) for v in emb)}]"
            row["embedding_model"] = embedding_model
            row["embedding_created_at"] = now_iso
        rows.append(row)

    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("file_chunks").insert(rows).execute()
    )
    return result.data


async def get_chunks_for_file(file_id: str, user_id: str) -> list[dict[str, Any]]:
    """Return all chunks for a file, ordered by chunk_index ascending.

    embedding_model is included so callers can determine whether a chunk has
    an embedding without fetching the full vector.
    The embedding column itself is intentionally excluded to avoid sending
    large arrays over the wire.
    """
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("file_chunks")
        .select("id, chunk_index, content, char_count, token_estimate, embedding_model")
        .eq("file_id", file_id)
        .eq("user_id", user_id)
        .order("chunk_index", desc=False)
        .execute()
    )
    return result.data


async def get_chunks_for_chat(chat_id: str, user_id: str) -> list[dict[str, Any]]:
    """Return all chunks associated with a chat session."""
    client = _client()
    result = await asyncio.to_thread(
        lambda: client.table("file_chunks")
        .select("id, file_id, chunk_index, content, char_count, token_estimate")
        .eq("chat_id", chat_id)
        .eq("user_id", user_id)
        .order("chunk_index", desc=False)
        .execute()
    )
    return result.data
