"""
Tests for native model tool calling via LangChain + LangGraph.

All tests run without a real Gemini API key. Provider calls are mocked
so the test suite stays fast and offline.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.tools.langchain_tools import _ALLOWED_TOOL_NAMES, build_langchain_tools


# ── langchain_tools: schema loading ───────────────────────────────────────────


def test_build_langchain_tools_returns_five_tools() -> None:
    tools = build_langchain_tools(user_id="u1")
    assert len(tools) == 5


def test_all_tool_names_are_in_allowed_set() -> None:
    tools = build_langchain_tools(user_id="u1")
    for t in tools:
        assert t.name in _ALLOWED_TOOL_NAMES, f"Unexpected tool name: {t.name}"


def test_each_tool_has_description() -> None:
    tools = build_langchain_tools(user_id="u1")
    for t in tools:
        assert t.description.strip(), f"Tool {t.name} has an empty description"


def test_retrieve_context_schema_has_query_field() -> None:
    tools = build_langchain_tools(user_id="u1")
    retrieve = next(t for t in tools if t.name == "retrieve_context")
    assert "query" in retrieve.args_schema.model_fields


def test_get_file_metadata_schema_has_file_id_field() -> None:
    tools = build_langchain_tools(user_id="u1")
    meta_tool = next(t for t in tools if t.name == "get_file_metadata")
    assert "file_id" in meta_tool.args_schema.model_fields


def test_retrieve_github_repo_context_schema_has_query_field() -> None:
    tools = build_langchain_tools(user_id="u1")
    gh_tool = next(t for t in tools if t.name == "retrieve_github_repo_context")
    assert "query" in gh_tool.args_schema.model_fields


# ── langchain_tools: no-arg tools have empty schema ───────────────────────────


def test_list_chat_files_schema_has_no_required_fields() -> None:
    tools = build_langchain_tools(user_id="u1")
    lct = next(t for t in tools if t.name == "list_chat_files")
    # _NoArgs schema has no fields
    assert len(lct.args_schema.model_fields) == 0


def test_list_github_files_schema_has_no_required_fields() -> None:
    tools = build_langchain_tools(user_id="u1")
    lgt = next(t for t in tools if t.name == "list_github_files_for_chat")
    assert len(lgt.args_schema.model_fields) == 0


# ── langchain_tools: tool execution returns safe strings ──────────────────────


@pytest.mark.asyncio
async def test_retrieve_context_returns_error_string_when_persistence_disabled() -> None:
    """retrieve_context returns a safe string (not raises) when DB is off."""
    tools = build_langchain_tools(user_id="u1", file_id="f1")
    retrieve = next(t for t in tools if t.name == "retrieve_context")
    result = await retrieve.ainvoke({"query": "what does this file do?"})
    assert isinstance(result, str)


@pytest.mark.asyncio
async def test_list_chat_files_returns_error_string_when_no_chat_id() -> None:
    tools = build_langchain_tools(user_id="u1", chat_id=None)
    lct = next(t for t in tools if t.name == "list_chat_files")
    result = await lct.ainvoke({})
    assert "No active chat session" in result


@pytest.mark.asyncio
async def test_list_github_files_returns_error_string_when_no_chat_id() -> None:
    tools = build_langchain_tools(user_id="u1", chat_id=None)
    lgt = next(t for t in tools if t.name == "list_github_files_for_chat")
    result = await lgt.ainvoke({})
    assert "No active chat session" in result


@pytest.mark.asyncio
async def test_retrieve_github_context_returns_error_string_when_no_chat_id() -> None:
    tools = build_langchain_tools(user_id="u1", chat_id=None)
    gh_tool = next(t for t in tools if t.name == "retrieve_github_repo_context")
    result = await gh_tool.ainvoke({"query": "architecture"})
    assert "No active chat session" in result


# ── native tool calling disabled → old deterministic behavior unchanged ────────


@pytest.mark.asyncio
async def test_graph_uses_deterministic_path_when_native_disabled() -> None:
    """With ENABLE_NATIVE_TOOL_CALLING=false, graph still returns a reply via local provider."""
    from app.services.graphs.chat_graph import chat_graph

    with patch("app.core.config.settings") as mock_settings:
        mock_settings.ENABLE_NATIVE_TOOL_CALLING = False
        mock_settings.DEFAULT_AI_PROVIDER = "local"

        result = await chat_graph.ainvoke({
            "message": "Hello",
            "messages": None,
            "file_context": None,
            "file_id": None,
            "user_id": "dev-user",
            "chat_id_for_rag": None,
            "rag_top_k": 4,
            "provider": "local",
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
        })

    assert result["error"] is None
    assert result["reply"] == "Echo: Hello"
    assert result["native_tool_calling_used"] is False


# ── execute_model_tool_calls: unknown tool is rejected ────────────────────────


@pytest.mark.asyncio
async def test_unknown_tool_call_is_rejected_safely() -> None:
    """An unknown tool name from the model must not execute anything."""
    from app.services.graphs.chat_graph import execute_model_tool_calls

    state = {
        "message": "test",
        "user_id": "u1",
        "file_id": None,
        "chat_id_for_rag": None,
        "rag_top_k": 4,
        "model_tool_calls": [
            {"name": "malicious_tool", "id": "call_xyz", "args": {"cmd": "rm -rf /"}}
        ],
        "model_tool_results": [],
        "tools_called_by_model": [],
    }
    result = await execute_model_tool_calls(state)  # type: ignore[arg-type]
    assert result["tools_called_by_model"] == []
    assert len(result["model_tool_results"]) == 1
    content = result["model_tool_results"][0]["content"]
    assert "not available" in content


# ── execute_model_tool_calls: tool failure does not crash chat ─────────────────


@pytest.mark.asyncio
async def test_tool_execution_failure_does_not_crash() -> None:
    """A RuntimeError inside a tool is captured as an error string, not raised."""
    from app.services.graphs.chat_graph import execute_model_tool_calls

    mock_tool = MagicMock()
    mock_tool.name = "retrieve_context"
    mock_tool.ainvoke = AsyncMock(side_effect=RuntimeError("DB unavailable"))

    with patch(
        "app.services.tools.langchain_tools.build_langchain_tools",
        return_value=[mock_tool],
    ):
        state = {
            "message": "test",
            "user_id": "u1",
            "file_id": None,
            "chat_id_for_rag": None,
            "rag_top_k": 4,
            "model_tool_calls": [
                {"name": "retrieve_context", "id": "call_abc", "args": {"query": "test"}}
            ],
            "model_tool_results": [],
            "tools_called_by_model": [],
        }
        result = await execute_model_tool_calls(state)  # type: ignore[arg-type]

    assert result["tools_called_by_model"] == []
    assert "Tool execution failed" in result["model_tool_results"][0]["content"]


# ── execute_model_tool_calls: successful tool sets rag_metadata ───────────────


@pytest.mark.asyncio
async def test_retrieve_context_tool_call_sets_rag_metadata() -> None:
    """When retrieve_context is called successfully, rag_metadata is set."""
    from app.services.graphs.chat_graph import execute_model_tool_calls

    mock_tool = MagicMock()
    mock_tool.name = "retrieve_context"
    mock_tool.ainvoke = AsyncMock(return_value="Relevant context here.")

    with patch(
        "app.services.tools.langchain_tools.build_langchain_tools",
        return_value=[mock_tool],
    ):
        state = {
            "message": "test",
            "user_id": "u1",
            "file_id": None,
            "chat_id_for_rag": None,
            "rag_top_k": 4,
            "model_tool_calls": [
                {"name": "retrieve_context", "id": "call_r1", "args": {"query": "test query"}}
            ],
            "model_tool_results": [],
            "tools_called_by_model": [],
        }
        result = await execute_model_tool_calls(state)  # type: ignore[arg-type]

    assert "retrieve_context" in result["tools_called_by_model"]
    assert result["rag_metadata"] is not None
    assert result["rag_metadata"]["used"] is True
    assert result["rag_metadata"]["mode"] == "native_tool_calling"


# ── stream_chat_response_with_native_tools: fallback on provider without get_llm


@pytest.mark.asyncio
async def test_native_streaming_falls_back_for_local_provider() -> None:
    """Local provider has no get_llm(); native streaming delegates to regular streaming."""
    from app.services.graphs.chat_graph import stream_chat_response_with_native_tools

    events = []
    async for raw in stream_chat_response_with_native_tools(
        message="Hello",
        provider_name="local",
    ):
        stripped = raw.strip()
        if stripped.startswith("data: "):
            events.append(json.loads(stripped[6:]))

    types = [e["type"] for e in events]
    assert "text-delta" in types
    assert "finish" in types


# ── stream_chat_response_with_native_tools: finish event carries tools_used ───


@pytest.mark.asyncio
async def test_native_streaming_finish_event_has_tools_used_key() -> None:
    """Even when no tools are called, finish event has a tools_used field."""
    from app.services.graphs.chat_graph import stream_chat_response_with_native_tools

    events = []
    async for raw in stream_chat_response_with_native_tools(
        message="Hello",
        provider_name="local",
    ):
        stripped = raw.strip()
        if stripped.startswith("data: "):
            events.append(json.loads(stripped[6:]))

    finish = next((e for e in events if e["type"] == "finish"), None)
    assert finish is not None
    assert "tools_used" in finish
    assert isinstance(finish["tools_used"], list)


# ── stream_chat_response_with_native_tools: phase-1 failure falls back ────────


@pytest.mark.asyncio
async def test_native_streaming_falls_back_when_phase1_raises() -> None:
    """If building/binding tools raises, fall back to regular streaming without crashing."""
    from app.services.graphs.chat_graph import stream_chat_response_with_native_tools

    with patch(
        "app.services.tools.langchain_tools.build_langchain_tools",
        side_effect=RuntimeError("langchain broken"),
    ):
        with patch(
            "app.services.graphs.chat_graph.get_provider",
            return_value=_make_mock_gemini_provider(),
        ):
            events = []
            async for raw in stream_chat_response_with_native_tools(
                message="Hello",
                provider_name="gemini",
            ):
                stripped = raw.strip()
                if stripped.startswith("data: "):
                    events.append(json.loads(stripped[6:]))

    types = [e["type"] for e in events]
    # Fallback to stream_chat_response also returns text-delta + finish
    assert "finish" in types


def _make_mock_gemini_provider() -> MagicMock:
    """Build a minimal mock that looks like GeminiProvider to the graph."""
    provider = MagicMock()
    provider.provider_name = "gemini"
    provider.model_name = "gemini-2.5-flash"

    # has get_llm → triggers native path
    provider.get_llm = MagicMock(side_effect=RuntimeError("no key"))

    async def _stream_chunks(msgs: list) -> None:  # type: ignore[misc]
        yield "Hello "
        yield "world"

    provider.stream_reply = MagicMock(return_value=_stream_chunks([]))
    return provider
