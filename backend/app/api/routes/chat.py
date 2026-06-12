import json
import time
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.core.config import settings
from app.schemas.chat import ChatRequest, ChatResponse, UsageInfo
from app.services.database.chat_repository import create_chat, save_message
from app.services.database.file_chunk_repository import get_chunks_for_file
from app.services.database.file_repository import attach_file_to_chat, get_uploaded_file
from app.services.database.supabase_client import is_persistence_enabled
from app.services.graphs.chat_graph import (
    ChatState,
    chat_graph,
    stream_chat_response,
    stream_chat_response_with_native_tools,
)
from app.services.limits.budget_tracker import check_daily_budget, log_usage
from app.services.limits.rate_limiter import check_chat_message_limit, record_chat_message
from app.services.rag.context_builder import build_rag_context
from app.services.rag.keyword_retriever import retrieve_relevant_chunks
from app.services.rag.vector_retriever import retrieve_semantic_chunks

router = APIRouter(prefix="/api")

_PREVIEW_CHARS = 200


def _build_sources_from_chunks(
    chunks: list[dict[str, Any]],
    file_id: str,
    filename: str,
    mode: str,
) -> list[dict[str, Any]]:
    return [
        {
            "file_id": chunk.get("file_id") or file_id,
            "filename": filename,
            "chunk_id": chunk.get("id", ""),
            "chunk_index": chunk.get("chunk_index", 0),
            "similarity": chunk.get("similarity") if mode == "vector" else None,
            "preview": chunk.get("content", "")[:_PREVIEW_CHARS],
        }
        for chunk in chunks
    ]


async def _resolve_file_context(
    file_id: str | None,
    file_context_body: Any,
    user_message: str,
    rag_top_k: int = 4,
) -> tuple[dict[str, str] | None, dict[str, Any] | None, list[dict[str, Any]], dict[str, Any] | None]:
    """
    Returns (file_context_dict, rag_info, sources, github_context).
    rag_info, sources, and github_context are non-None only when applicable.
    """
    if file_id and is_persistence_enabled():
        record = await get_uploaded_file(file_id, settings.DEV_USER_ID)
        if record:
            chunks = await get_chunks_for_file(file_id, settings.DEV_USER_ID)
            if chunks:
                if settings.ENABLE_VECTOR_RAG:
                    relevant, mode = await retrieve_semantic_chunks(
                        user_id=settings.DEV_USER_ID,
                        query=user_message,
                        chunks=chunks,
                        file_id=file_id,
                        top_k=rag_top_k,
                        similarity_threshold=settings.RAG_SIMILARITY_THRESHOLD,
                    )
                else:
                    relevant = retrieve_relevant_chunks(user_message, chunks, top_k=rag_top_k)
                    mode = "keyword"

                rag_context = build_rag_context(record["filename"], relevant)
                rag_info: dict[str, Any] = {
                    "used": True,
                    "mode": mode,
                    "top_k": rag_top_k,
                    "chunk_count": len(relevant),
                }
                sources = _build_sources_from_chunks(relevant, file_id, record["filename"], mode)
                github_context: dict[str, Any] | None = None
                if record.get("source") == "github":
                    owner = record.get("source_owner") or ""
                    repo = record.get("source_repo") or ""
                    github_context = {
                        "used": True,
                        "file_count": 1,
                        "repo_names": [f"{owner}/{repo}"] if owner and repo else [],
                        "mode": "imported_files",
                    }
                return {"filename": record["filename"], "content": rag_context}, rag_info, sources, github_context

            return {"filename": record["filename"], "content": record["content"]}, None, [], None

    if file_context_body is not None:
        return file_context_body.model_dump(), None, [], None

    return None, None, [], None


def _raise_429(check_result: dict[str, Any]) -> None:
    raise HTTPException(
        status_code=429,
        detail={
            "error": "rate_limit_exceeded",
            "limit_type": check_result.get("limit_type", "unknown"),
            "message": check_result.get("message", "Rate limit exceeded"),
        },
    )


async def _streamed_with_persistence(
    message: str,
    provider_name: str,
    messages_payload: list[dict[str, str]] | None,
    chat_id: str | None,
    user_id: str,
    route: str,
    file_context: dict[str, str] | None = None,
    rag_info: dict[str, Any] | None = None,
    sources: list[dict[str, Any]] | None = None,
    github_context: dict[str, Any] | None = None,
    file_id: str | None = None,
    rag_top_k: int = 4,
) -> AsyncGenerator[str, None]:
    full_text = ""
    usage_data: dict[str, Any] | None = None
    start_time = time.monotonic()

    if settings.ENABLE_NATIVE_TOOL_CALLING:
        base_gen = stream_chat_response_with_native_tools(
            message=message,
            provider_name=provider_name,
            messages=messages_payload,
            file_context=file_context,
            user_id=user_id,
            file_id=file_id,
            chat_id=chat_id,
            rag_top_k=rag_top_k,
        )
    else:
        base_gen = stream_chat_response(message, provider_name, messages_payload, file_context)

    async for raw in base_gen:
        stripped = raw.strip()
        if stripped.startswith("data: "):
            try:
                event = json.loads(stripped[6:])
            except json.JSONDecodeError:
                yield raw
                continue

            if event.get("type") == "text-delta":
                full_text += event.get("content", "")

            elif event.get("type") == "finish":
                usage_data = event.get("usage")
                duration_ms = int((time.monotonic() - start_time) * 1000)

                if is_persistence_enabled() and chat_id and full_text:
                    await save_message(
                        chat_id,
                        "assistant",
                        full_text,
                        usage=usage_data,
                        model=usage_data.get("model") if usage_data else None,
                        provider=usage_data.get("provider") if usage_data else None,
                    )

                # For native tool calling the finish event already carries
                # tools_used; derive rag_used from that when no pre-computed
                # rag_info was set.
                tools_used: list[str] = event.get("tools_used") or []
                effective_rag_info = rag_info
                if not effective_rag_info and tools_used:
                    retrieval_tools = {"retrieve_context", "retrieve_github_repo_context"}
                    if set(tools_used) & retrieval_tools:
                        effective_rag_info = {
                            "used": True,
                            "mode": "native_tool_calling",
                            "chunk_count": 0,
                        }

                await log_usage(
                    user_id=user_id,
                    route=route,
                    provider=usage_data.get("provider") if usage_data else None,
                    model=usage_data.get("model") if usage_data else None,
                    chat_id=chat_id,
                    input_tokens=usage_data.get("input_tokens", 0) if usage_data else 0,
                    output_tokens=usage_data.get("output_tokens", 0) if usage_data else 0,
                    total_tokens=usage_data.get("total_tokens", 0) if usage_data else 0,
                    estimated_cost=usage_data.get("estimated_cost", 0.0) if usage_data else 0.0,
                    rag_used=bool(effective_rag_info and effective_rag_info.get("used")),
                    rag_mode=effective_rag_info.get("mode") if effective_rag_info else None,
                    duration_ms=duration_ms,
                )

                event["chat_id"] = chat_id
                if effective_rag_info:
                    event["rag"] = effective_rag_info
                if sources:
                    event["sources"] = sources
                if github_context:
                    event["github_context"] = github_context
                # tools_used already present in event when native tool calling ran
                yield f"data: {json.dumps(event)}\n\n"
                continue

        yield raw


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest) -> ChatResponse:
    user_id = settings.DEV_USER_ID
    provider_name = body.provider or settings.DEFAULT_AI_PROVIDER

    # Rate limit checks
    msg_check = await check_chat_message_limit(user_id)
    if not msg_check["allowed"]:
        _raise_429(msg_check)
    budget_check = await check_daily_budget(user_id)
    if not budget_check["allowed"]:
        _raise_429(budget_check)

    # Record the message attempt before running the graph
    await record_chat_message(user_id, "/api/chat")

    messages_payload = (
        [m.model_dump() for m in body.messages] if body.messages else None
    )
    file_context_fallback = body.file_context.model_dump() if body.file_context else None

    chat_id = body.chat_id
    if is_persistence_enabled():
        if not chat_id:
            new_chat = await create_chat(user_id, title=body.message[:60])
            chat_id = new_chat["id"]
        await save_message(chat_id, "user", body.message)
        if body.file_id and chat_id:
            await attach_file_to_chat(body.file_id, chat_id, user_id)

    start_time = time.monotonic()
    result: ChatState = await chat_graph.ainvoke(
        {
            "message": body.message,
            "messages": messages_payload,
            "file_context": file_context_fallback,
            "file_id": body.file_id,
            "user_id": user_id,
            "chat_id_for_rag": chat_id,
            "rag_top_k": body.rag_top_k,
            "provider": provider_name,
            "reply": None,
            "usage": None,
            "error": None,
            "error_status": None,
            "tool_calls": [],
            "tool_results": [],
            "retrieved_context": None,
            "sources": [],
            "rag_metadata": None,
            "github_context": None,
            "model_tool_calls": [],
            "model_tool_results": [],
            "tools_called_by_model": [],
            "native_tool_calling_used": False,
        },
        config={
            "tags": ["devtalk-ai"],
            "metadata": {
                "environment": settings.APP_ENV,
                "provider": provider_name,
                "route": "/api/chat",
            },
        },
    )
    duration_ms = int((time.monotonic() - start_time) * 1000)

    if result["error"]:
        raise HTTPException(
            status_code=result["error_status"] or 500,
            detail=result["error"],
        )

    usage_data = result["usage"] or {}
    reply = result["reply"] or ""
    sources = result.get("sources") or []
    rag_metadata = result.get("rag_metadata")
    github_context = result.get("github_context")
    tools_used = result.get("tools_called_by_model") or []

    if is_persistence_enabled() and chat_id:
        await save_message(
            chat_id,
            "assistant",
            reply,
            usage=usage_data,
            model=usage_data.get("model"),
            provider=usage_data.get("provider"),
        )

    await log_usage(
        user_id=user_id,
        route="/api/chat",
        provider=usage_data.get("provider"),
        model=usage_data.get("model"),
        chat_id=chat_id,
        input_tokens=usage_data.get("input_tokens", 0),
        output_tokens=usage_data.get("output_tokens", 0),
        total_tokens=usage_data.get("total_tokens", 0),
        estimated_cost=float(usage_data.get("estimated_cost", 0.0)),
        rag_used=bool(rag_metadata and rag_metadata.get("used")),
        rag_mode=rag_metadata.get("mode") if rag_metadata else None,
        tool_count=len(tools_used) or len(result.get("tool_calls") or []),
        duration_ms=duration_ms,
    )

    return ChatResponse(
        reply=reply,
        usage=UsageInfo(**usage_data),
        chat_id=chat_id,
        sources=sources,
        rag=rag_metadata,
        github_context=github_context,
        tools_used=tools_used,
    )


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest) -> StreamingResponse:
    user_id = settings.DEV_USER_ID
    provider_name = body.provider or settings.DEFAULT_AI_PROVIDER

    # Rate limit checks
    msg_check = await check_chat_message_limit(user_id)
    if not msg_check["allowed"]:
        _raise_429(msg_check)
    budget_check = await check_daily_budget(user_id)
    if not budget_check["allowed"]:
        _raise_429(budget_check)

    # Record before starting the stream
    await record_chat_message(user_id, "/api/chat/stream")

    messages_payload = (
        [m.model_dump() for m in body.messages] if body.messages else None
    )

    if settings.ENABLE_NATIVE_TOOL_CALLING:
        # Skip pre-computed RAG; native tool calling handles retrieval internally.
        # Only pass raw file_context from the request body as a lightweight fallback.
        file_context_dict = body.file_context.model_dump() if body.file_context else None
        rag_info, sources, github_context = None, [], None
    else:
        file_context_dict, rag_info, sources, github_context = await _resolve_file_context(
            body.file_id, body.file_context, body.message, body.rag_top_k
        )

    chat_id = body.chat_id
    if is_persistence_enabled():
        if not chat_id:
            new_chat = await create_chat(user_id, title=body.message[:60])
            chat_id = new_chat["id"]
        await save_message(chat_id, "user", body.message)
        if body.file_id and chat_id:
            await attach_file_to_chat(body.file_id, chat_id, user_id)

    return StreamingResponse(
        _streamed_with_persistence(
            body.message, provider_name, messages_payload, chat_id,
            user_id=user_id, route="/api/chat/stream",
            file_context=file_context_dict, rag_info=rag_info,
            sources=sources, github_context=github_context,
            file_id=body.file_id, rag_top_k=body.rag_top_k,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
