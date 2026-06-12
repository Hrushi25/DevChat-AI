import asyncio
import logging
from typing import Any

from app.services.database.supabase_client import get_supabase_client
from app.services.rag.embeddings import generate_embedding
from app.services.rag.keyword_retriever import retrieve_relevant_chunks

logger = logging.getLogger(__name__)


async def retrieve_semantic_chunks(
    user_id: str,
    query: str,
    chunks: list[dict[str, Any]],
    file_id: str | None = None,
    chat_id: str | None = None,
    top_k: int = 4,
    similarity_threshold: float = 0.5,
) -> tuple[list[dict[str, Any]], str]:
    """
    Retrieve semantically relevant chunks using pgvector cosine similarity.

    Tries vector search first. Falls back to keyword retrieval if:
      - GEMINI_API_KEY is not set
      - the Supabase RPC call fails
      - the vector search returns no results above the similarity threshold

    Returns (selected_chunks, mode) where mode is "vector" or "keyword".
    chunks is used as the keyword-retrieval fallback pool.
    """
    try:
        client = get_supabase_client()
        if client is None:
            raise RuntimeError("Supabase client not initialised")

        embedding = generate_embedding(query)

        params: dict[str, Any] = {
            "query_embedding": embedding,
            "match_user_id": user_id,
            "match_count": top_k,
            "similarity_threshold": similarity_threshold,
        }
        if file_id:
            params["match_file_id"] = file_id
        if chat_id:
            params["match_chat_id"] = chat_id

        result = await asyncio.to_thread(
            lambda: client.rpc("match_file_chunks", params).execute()
        )

        if result.data:
            return result.data, "vector"

        logger.info(
            "Vector search returned no results above threshold %.2f — falling back to keyword",
            similarity_threshold,
        )

    except Exception as exc:
        logger.warning("Vector retrieval failed, falling back to keyword: %s", exc)

    return retrieve_relevant_chunks(query, chunks, top_k=top_k), "keyword"
