import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.schemas.chat import ChatRequest, FileContext
from app.services.graphs.chat_graph import build_messages_with_file_context


# ── Schema validation ─────────────────────────────────────────────────────────


def test_chat_request_accepts_file_context() -> None:
    req = ChatRequest(
        message="What is the project name?",
        file_context=FileContext(filename="notes.txt", content="Project name: Devtalk AI"),
    )
    assert req.file_context is not None
    assert req.file_context.filename == "notes.txt"
    assert req.file_context.content == "Project name: Devtalk AI"


def test_chat_request_without_file_context_is_valid() -> None:
    req = ChatRequest(message="Hello")
    assert req.file_context is None


def test_empty_file_context_content_is_rejected() -> None:
    with pytest.raises(Exception):
        FileContext(filename="notes.txt", content="   ")


def test_empty_file_context_filename_is_rejected() -> None:
    with pytest.raises(Exception):
        FileContext(filename="  ", content="some content")


# ── Context builder ───────────────────────────────────────────────────────────


def test_context_builder_returns_none_when_no_file_context() -> None:
    result = build_messages_with_file_context(None, None)
    assert result is None


def test_context_builder_includes_filename_and_content() -> None:
    fc = {"filename": "notes.txt", "content": "Project name: Devtalk AI"}
    result = build_messages_with_file_context(None, fc)
    assert result is not None
    assert len(result) == 1
    assert result[0]["role"] == "system"
    assert "notes.txt" in result[0]["content"]
    assert "Project name: Devtalk AI" in result[0]["content"]


def test_context_builder_prepends_to_existing_messages() -> None:
    messages = [{"role": "user", "content": "Hello"}]
    fc = {"filename": "test.txt", "content": "Some data"}
    result = build_messages_with_file_context(messages, fc)
    assert result is not None
    assert len(result) == 2
    assert result[0]["role"] == "system"
    assert result[1]["role"] == "user"


# ── Streaming route with file_context ────────────────────────────────────────


@pytest.mark.asyncio
async def test_stream_with_local_provider_and_file_context() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat/stream",
            json={
                "message": "What is the project name?",
                "file_context": {
                    "filename": "notes.txt",
                    "content": "Project name: Devtalk AI",
                },
            },
        )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_stream_file_context_finish_event_has_usage() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat/stream",
            json={
                "message": "Hello",
                "file_context": {"filename": "a.txt", "content": "Hello world"},
            },
        )
    finish_event = next(
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and '"finish"' in line
    )
    assert finish_event["type"] == "finish"
    assert finish_event["usage"] is not None
