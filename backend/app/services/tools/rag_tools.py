import logging
from typing import Any

from app.core.config import settings
from app.services.database.file_chunk_repository import get_chunks_for_chat, get_chunks_for_file
from app.services.database.file_repository import get_uploaded_file
from app.services.database.supabase_client import is_persistence_enabled
from app.services.rag.context_builder import build_rag_context
from app.services.rag.keyword_retriever import retrieve_relevant_chunks
from app.services.tools.base import ToolResult, make_error

logger = logging.getLogger(__name__)

_PREVIEW_CHARS = 200


def _build_sources(
    chunks: list[dict[str, Any]],
    fallback_file_id: str | None,
    filename: str | None,
    mode: str,
) -> list[dict[str, Any]]:
    return [
        {
            "file_id": chunk.get("file_id") or fallback_file_id or "",
            "filename": filename,
            "chunk_id": chunk.get("id", ""),
            "chunk_index": chunk.get("chunk_index", 0),
            "similarity": chunk.get("similarity") if mode == "vector" else None,
            "preview": chunk.get("content", "")[:_PREVIEW_CHARS],
        }
        for chunk in chunks
    ]


async def retrieve_context_tool(
    user_id: str,
    query: str,
    file_id: str | None = None,
    chat_id: str | None = None,
    top_k: int = 4,
) -> ToolResult:
    """
    Retrieve semantically or keyword-relevant chunks for a query.

    Tries vector search when ENABLE_VECTOR_RAG=true, falls back to keyword.
    Returns the formatted context string plus source attribution metadata.
    Never crashes — returns a failed ToolResult on any exception.
    """
    if not is_persistence_enabled():
        return make_error("retrieve_context_tool", "Persistence is not enabled.")

    if not file_id and not chat_id:
        return make_error("retrieve_context_tool", "No file_id or chat_id provided.")

    try:
        if file_id:
            return await _retrieve_for_file(user_id, query, file_id, top_k)
        return await _retrieve_for_chat(user_id, query, chat_id or "", top_k)
    except Exception as exc:
        logger.warning("retrieve_context_tool failed: %s", exc)
        return make_error("retrieve_context_tool", str(exc))


async def _retrieve_for_file(
    user_id: str, query: str, file_id: str, top_k: int
) -> ToolResult:
    record = await get_uploaded_file(file_id, user_id)
    if not record:
        return make_error("retrieve_context_tool", f"File {file_id} not found.")

    chunks = await get_chunks_for_file(file_id, user_id)
    if not chunks:
        return make_error("retrieve_context_tool", "No chunks found for this file.")

    relevant, mode = await _run_retrieval(user_id, query, chunks, file_id=file_id, top_k=top_k)
    if not relevant:
        return make_error("retrieve_context_tool", "No relevant chunks found.")

    filename = record["filename"]
    context = build_rag_context(filename, relevant)
    sources = _build_sources(relevant, file_id, filename, mode)
    return {
        "tool_name": "retrieve_context_tool",
        "success": True,
        "content": context,
        "metadata": {"mode": mode, "chunk_count": len(relevant), "sources": sources},
        "error": None,
    }


async def _retrieve_for_chat(
    user_id: str, query: str, chat_id: str, top_k: int
) -> ToolResult:
    chunks = await get_chunks_for_chat(chat_id, user_id)
    if not chunks:
        return make_error("retrieve_context_tool", "No chunks found for this chat.")

    relevant, mode = await _run_retrieval(user_id, query, chunks, chat_id=chat_id, top_k=top_k)
    if not relevant:
        return make_error("retrieve_context_tool", "No relevant chunks found.")

    # Chat-level chunks already have file_id; filename lookup would require extra queries.
    context = build_rag_context("uploaded files", relevant)
    sources = _build_sources(relevant, None, None, mode)
    return {
        "tool_name": "retrieve_context_tool",
        "success": True,
        "content": context,
        "metadata": {"mode": mode, "chunk_count": len(relevant), "sources": sources},
        "error": None,
    }


async def _run_retrieval(
    user_id: str,
    query: str,
    chunks: list[dict[str, Any]],
    file_id: str | None = None,
    chat_id: str | None = None,
    top_k: int = 4,
) -> tuple[list[dict[str, Any]], str]:
    if settings.ENABLE_VECTOR_RAG:
        from app.services.rag.vector_retriever import retrieve_semantic_chunks

        return await retrieve_semantic_chunks(
            user_id=user_id,
            query=query,
            chunks=chunks,
            file_id=file_id,
            chat_id=chat_id,
            top_k=top_k,
            similarity_threshold=settings.RAG_SIMILARITY_THRESHOLD,
        )
    return retrieve_relevant_chunks(query, chunks, top_k=top_k), "keyword"
