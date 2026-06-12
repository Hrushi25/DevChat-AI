"""
Tests for the deterministic tool-calling layer and its integration with the graph.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.tools.tool_router import decide_required_tools


# ── decide_required_tools unit tests ──────────────────────────────────────────


def test_decide_returns_retrieve_when_file_id_given() -> None:
    tools = decide_required_tools("What is in this file?", file_id="file-123", chat_id=None)
    assert len(tools) == 1
    assert tools[0]["name"] == "retrieve_context_tool"


def test_decide_returns_empty_for_plain_chat() -> None:
    tools = decide_required_tools("Hello, how are you?", file_id=None, chat_id=None)
    assert tools == []


def test_decide_returns_empty_for_chat_without_context_keywords() -> None:
    tools = decide_required_tools("What is the weather today?", file_id=None, chat_id="chat-1")
    assert tools == []


def test_decide_returns_list_and_retrieve_for_chat_with_keyword() -> None:
    tools = decide_required_tools("Explain the uploaded code", file_id=None, chat_id="chat-1")
    names = [t["name"] for t in tools]
    assert "list_chat_files_tool" in names
    assert "retrieve_context_tool" in names


def test_decide_file_id_takes_priority_over_chat_id() -> None:
    tools = decide_required_tools("What does the code do?", file_id="f-1", chat_id="c-1")
    assert len(tools) == 1
    assert tools[0]["name"] == "retrieve_context_tool"


# ── retrieve_context_tool mockability ─────────────────────────────────────────


@pytest.mark.asyncio
async def test_retrieve_context_tool_is_mockable() -> None:
    """Tool can be patched for unit tests that don't need real DB."""
    mock_result = {
        "tool_name": "retrieve_context_tool",
        "success": True,
        "content": "Relevant chunk content here.",
        "metadata": {"mode": "keyword", "chunk_count": 2, "sources": []},
        "error": None,
    }
    with patch(
        "app.services.tools.rag_tools.retrieve_context_tool",
        new=AsyncMock(return_value=mock_result),
    ) as mock_fn:
        from app.services.tools.rag_tools import retrieve_context_tool
        result = await retrieve_context_tool(
            user_id="u1", query="test", file_id="f1", chat_id=None
        )
    assert result["success"] is True
    assert "chunk" in result["content"]


# ── graph integration: failed tool does not crash chat ─────────────────────────


@pytest.mark.asyncio
async def test_failed_tool_does_not_crash_graph() -> None:
    """An exception in execute_tools is swallowed; chat still returns a reply."""
    from app.services.graphs.chat_graph import chat_graph

    with patch(
        "app.services.tools.rag_tools.retrieve_context_tool",
        new=AsyncMock(side_effect=RuntimeError("DB is down")),
    ):
        result = await chat_graph.ainvoke(
            {
                "message": "Tell me about the code",
                "messages": None,
                "file_context": None,
                "file_id": "broken-file-id",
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
            }
        )

    assert result["error"] is None
    assert result["reply"] is not None
    assert result["retrieved_context"] is None


# ── graph integration: non-streaming returns sources ──────────────────────────


@pytest.mark.asyncio
async def test_non_streaming_graph_returns_sources_when_tool_succeeds() -> None:
    """When retrieve_context_tool succeeds, graph result has sources and rag_metadata."""
    mock_sources = [{"file_id": "f1", "filename": "foo.py", "chunk_index": 0, "preview": "x"}]
    mock_result = {
        "tool_name": "retrieve_context_tool",
        "success": True,
        "content": "Here is the context.",
        "metadata": {"mode": "keyword", "chunk_count": 1, "sources": mock_sources},
        "error": None,
    }
    from app.services.graphs.chat_graph import chat_graph

    with patch(
        "app.services.tools.rag_tools.retrieve_context_tool",
        new=AsyncMock(return_value=mock_result),
    ):
        result = await chat_graph.ainvoke(
            {
                "message": "What does foo.py do?",
                "messages": None,
                "file_context": None,
                "file_id": "f1",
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
            }
        )

    assert result["error"] is None
    assert result["reply"] is not None
    assert result["sources"] == mock_sources
    assert result["rag_metadata"] is not None
    assert result["rag_metadata"]["used"] is True


# ── streaming: finish event contains sources when file_id present ──────────────


@pytest.mark.asyncio
async def test_stream_with_file_id_finish_event_has_sources() -> None:
    """Streaming route's finish event includes 'sources' when _resolve_file_context returns them."""
    mock_chunk = MagicMock()
    mock_chunk.id = "chunk-1"
    mock_chunk.content = "def hello(): pass"
    mock_chunk.chunk_index = 0
    mock_chunk.similarity = 0.9

    mock_record = {"filename": "hello.py", "content": "def hello(): pass"}
    mock_chunks = [{"id": "c1", "content": "def hello(): pass", "chunk_index": 0}]
    mock_relevant = [{"id": "c1", "content": "def hello(): pass", "chunk_index": 0}]

    with (
        patch(
            "app.api.routes.chat.get_uploaded_file",
            new=AsyncMock(return_value=mock_record),
        ),
        patch(
            "app.api.routes.chat.get_chunks_for_file",
            new=AsyncMock(return_value=mock_chunks),
        ),
        patch(
            "app.api.routes.chat.retrieve_relevant_chunks",
            return_value=mock_relevant,
        ),
        patch(
            "app.core.config.settings",
            **{"ENABLE_VECTOR_RAG": False, "DEV_USER_ID": "dev-user",
               "RAG_SIMILARITY_THRESHOLD": 0.7},
        ),
    ):
        from app.api.routes.chat import _resolve_file_context

        _ctx, _rag, sources, _gh_ctx = await _resolve_file_context(
            file_id="file-1",
            file_context_body=None,
            user_message="explain hello",
            rag_top_k=4,
        )

    assert isinstance(sources, list)
    assert len(sources) == 1
    assert sources[0]["filename"] == "hello.py"


# ── non-streaming route still works without file_id ───────────────────────────


@pytest.mark.asyncio
async def test_non_streaming_plain_chat_works() -> None:
    """Plain chat with no file_id goes through graph and returns a reply."""
    from app.services.graphs.chat_graph import chat_graph

    result = await chat_graph.ainvoke(
        {
            "message": "Hello world",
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
        }
    )

    assert result["error"] is None
    assert result["reply"] == "Echo: Hello world"
    assert result["sources"] == []
    assert result["rag_metadata"] is None
