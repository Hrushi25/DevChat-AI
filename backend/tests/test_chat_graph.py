import json

import pytest

from app.services.graphs.chat_graph import ChatState, chat_graph, stream_chat_response


def _state(message: str, provider: str = "local") -> ChatState:
    return {
        "message": message,
        "messages": None,
        "file_context": None,
        "file_id": None,
        "user_id": "dev-user",
        "chat_id_for_rag": None,
        "rag_top_k": 4,
        "provider": provider,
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
    }


@pytest.mark.asyncio
async def test_graph_local_provider_returns_echo() -> None:
    result: ChatState = await chat_graph.ainvoke(_state("Hello"))
    assert result["error"] is None
    assert result["reply"] == "Echo: Hello"
    assert result["usage"] is not None
    assert result["usage"]["provider"] == "local"
    assert result["usage"]["model"] == "echo-simulator"
    assert result["usage"]["input_tokens"] > 0
    assert result["usage"]["output_tokens"] > 0


@pytest.mark.asyncio
async def test_graph_usage_token_math() -> None:
    result: ChatState = await chat_graph.ainvoke(_state("Hi"))
    usage = result["usage"]
    assert usage is not None
    assert usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"]


@pytest.mark.asyncio
async def test_graph_empty_message_sets_error() -> None:
    result: ChatState = await chat_graph.ainvoke(_state(""))
    assert result["error"] is not None
    assert result["reply"] is None
    assert result["error_status"] == 400


@pytest.mark.asyncio
async def test_graph_whitespace_message_sets_error() -> None:
    result: ChatState = await chat_graph.ainvoke(_state("   "))
    assert result["error"] is not None
    assert result["error_status"] == 400


@pytest.mark.asyncio
async def test_graph_invalid_provider_sets_error() -> None:
    result: ChatState = await chat_graph.ainvoke(_state("Hello", provider="openai"))
    assert result["error"] is not None
    assert result["error_status"] == 400
    assert result["reply"] is None


# ── stream_chat_response unit tests ───────────────────────────────────────────


async def _collect(gen: object) -> list[dict]:
    """Drain an async generator and parse every SSE data line."""
    events = []
    async for line in gen:  # type: ignore[union-attr]
        line = line.strip()
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


@pytest.mark.asyncio
async def test_stream_local_yields_text_delta() -> None:
    events = await _collect(stream_chat_response("Hello", "local"))
    types = [e["type"] for e in events]
    assert "text-delta" in types


@pytest.mark.asyncio
async def test_stream_local_yields_finish_with_usage() -> None:
    events = await _collect(stream_chat_response("Hello", "local"))
    finish = next(e for e in events if e["type"] == "finish")
    assert finish["usage"] is not None
    assert finish["usage"]["provider"] == "local"
    assert finish["usage"]["input_tokens"] > 0
    assert finish["usage"]["output_tokens"] > 0


@pytest.mark.asyncio
async def test_stream_empty_message_yields_error_then_finish() -> None:
    events = await _collect(stream_chat_response("", "local"))
    types = [e["type"] for e in events]
    assert "error" in types
    assert "finish" in types
    assert events[0]["type"] == "error"


@pytest.mark.asyncio
async def test_stream_invalid_provider_yields_error_then_finish() -> None:
    events = await _collect(stream_chat_response("Hello", "openai"))
    types = [e["type"] for e in events]
    assert "error" in types
    assert "finish" in types
    assert events[0]["type"] == "error"
