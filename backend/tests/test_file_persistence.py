from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.schemas.chat import ChatRequest


# ── Upload response shape ─────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_upload_response_always_includes_file_id_field() -> None:
    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/files/upload",
                files={"file": ("test.txt", b"Hello world", "text/plain")},
            )
    assert response.status_code == 200
    assert "file_id" in response.json()


@pytest.mark.asyncio
async def test_upload_without_persistence_returns_null_file_id_and_zero_chunks() -> None:
    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/files/upload",
                files={"file": ("notes.txt", b"content here", "text/plain")},
            )
    assert response.status_code == 200
    body = response.json()
    assert body["file_id"] is None
    assert body["chunk_count"] == 0


@pytest.mark.asyncio
async def test_upload_with_persistence_saves_and_returns_file_id_and_chunk_count() -> None:
    fake_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    fake_chunks = [{"id": "c1"}, {"id": "c2"}]
    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.api.routes.files.save_uploaded_file",
            new=AsyncMock(return_value={"id": fake_id}),
        ),
        patch(
            "app.api.routes.files.save_file_chunks",
            new=AsyncMock(return_value=fake_chunks),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/files/upload",
                files={"file": ("data.txt", b"some content", "text/plain")},
            )
    assert response.status_code == 200
    body = response.json()
    assert body["file_id"] == fake_id
    # "some content" is a single short chunk
    assert body["chunk_count"] == 1


# ── ChatRequest schema ────────────────────────────────────────────────────────


def test_chat_request_accepts_file_id() -> None:
    req = ChatRequest(message="Hello", file_id="some-uuid")
    assert req.file_id == "some-uuid"


def test_chat_request_file_id_defaults_to_none() -> None:
    req = ChatRequest(message="Hello")
    assert req.file_id is None


def test_chat_request_rag_top_k_defaults_to_4() -> None:
    req = ChatRequest(message="Hello")
    assert req.rag_top_k == 4


def test_chat_request_rag_top_k_accepts_custom_value() -> None:
    req = ChatRequest(message="Hello", rag_top_k=6)
    assert req.rag_top_k == 6


# ── GET /api/chats/{chat_id}/files ────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_files_endpoint_returns_empty_when_persistence_disabled() -> None:
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/chats/some-chat-id/files")
    assert response.status_code == 200
    body = response.json()
    assert body["chat_id"] == "some-chat-id"
    assert body["files"] == []


@pytest.mark.asyncio
async def test_chat_files_endpoint_returns_list_when_persistence_enabled() -> None:
    fake_files = [
        {
            "id": "file-1",
            "filename": "notes.txt",
            "size_bytes": 12,
            "line_count": 1,
            "char_count": 12,
            "preview": "Hello world!",
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    ]
    with (
        patch("app.api.routes.chats.is_persistence_enabled", return_value=True),
        patch(
            "app.api.routes.chats.list_uploaded_files_for_chat",
            new=AsyncMock(return_value=fake_files),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/chats/some-chat-id/files")
    assert response.status_code == 200
    body = response.json()
    assert len(body["files"]) == 1
    assert body["files"][0]["filename"] == "notes.txt"


# ── GET /api/files/{file_id}/chunks ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_file_chunks_endpoint_returns_empty_when_persistence_disabled() -> None:
    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/files/some-file-id/chunks")
    assert response.status_code == 200
    body = response.json()
    assert body["file_id"] == "some-file-id"
    assert body["chunks"] == []


@pytest.mark.asyncio
async def test_file_chunks_endpoint_returns_chunks_when_persistence_enabled() -> None:
    fake_rows = [
        {
            "id": "chunk-1",
            "chunk_index": 0,
            "content": "Hello world, this is a test chunk.",
            "char_count": 34,
            "token_estimate": 8,
            "embedding_model": None,
        }
    ]
    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.api.routes.files.get_chunks_for_file",
            new=AsyncMock(return_value=fake_rows),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/files/some-file-id/chunks")
    assert response.status_code == 200
    body = response.json()
    assert len(body["chunks"]) == 1
    chunk = body["chunks"][0]
    assert chunk["chunk_index"] == 0
    assert chunk["char_count"] == 34
    assert "Hello world" in chunk["preview"]
    # Raw embedding vectors must never be exposed in the API response
    assert "embedding" not in chunk


@pytest.mark.asyncio
async def test_file_chunks_endpoint_includes_embedding_metadata_when_available() -> None:
    fake_rows = [
        {
            "id": "chunk-2",
            "chunk_index": 0,
            "content": "Embedded chunk content.",
            "char_count": 23,
            "token_estimate": 5,
            "embedding_model": "models/gemini-embedding-001",
        }
    ]
    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.api.routes.files.get_chunks_for_file",
            new=AsyncMock(return_value=fake_rows),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/files/chunk-file-id/chunks")
    assert response.status_code == 200
    chunk = response.json()["chunks"][0]
    assert chunk["has_embedding"] is True
    assert chunk["embedding_model"] == "models/gemini-embedding-001"
    assert "embedding" not in chunk


@pytest.mark.asyncio
async def test_file_chunks_endpoint_404_when_no_chunks() -> None:
    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.api.routes.files.get_chunks_for_file",
            new=AsyncMock(return_value=[]),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/files/missing-file-id/chunks")
    assert response.status_code == 404


# ── Stream with file_id ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_stream_with_file_id_ignored_when_persistence_disabled() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/chat/stream",
                json={"message": "Hello", "file_id": "some-file-id"},
            )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_stream_rag_mode_is_keyword_when_vector_rag_disabled() -> None:
    """When ENABLE_VECTOR_RAG=False the finish event must carry mode=keyword."""
    fake_file = {"id": "f1", "filename": "notes.txt", "content": "Project Devtalk AI"}
    fake_chunks = [{"id": "c1", "chunk_index": 0, "content": "Project Devtalk AI"}]
    with (
        patch("app.api.routes.chat.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chat.get_uploaded_file", new=AsyncMock(return_value=fake_file)),
        patch("app.api.routes.chat.get_chunks_for_file", new=AsyncMock(return_value=fake_chunks)),
        patch("app.api.routes.chat.settings") as mock_settings,
        patch("app.api.routes.chat.create_chat", new=AsyncMock(return_value={"id": "chat-1"})),
        patch("app.api.routes.chat.save_message", new=AsyncMock()),
        patch("app.api.routes.chat.attach_file_to_chat", new=AsyncMock()),
    ):
        mock_settings.DEV_USER_ID = "dev-user"
        mock_settings.DEFAULT_AI_PROVIDER = "local"
        mock_settings.ENABLE_VECTOR_RAG = False
        mock_settings.ENABLE_NATIVE_TOOL_CALLING = False
        mock_settings.RAG_SIMILARITY_THRESHOLD = 0.5
        mock_settings.APP_ENV = "development"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/chat/stream",
                json={"message": "What is the project name?", "file_id": "f1"},
            )
    assert response.status_code == 200
    assert '"mode": "keyword"' in response.text


@pytest.mark.asyncio
async def test_stream_with_file_id_uses_rag_when_chunks_exist() -> None:
    fake_file = {
        "id": "fake-id",
        "filename": "notes.txt",
        "content": "Project name: Devtalk AI",
    }
    fake_chunks = [
        {"id": "c1", "chunk_index": 0, "content": "Project name: Devtalk AI"},
    ]
    with (
        patch("app.api.routes.chat.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chat.get_uploaded_file", new=AsyncMock(return_value=fake_file)),
        patch("app.api.routes.chat.get_chunks_for_file", new=AsyncMock(return_value=fake_chunks)),
        patch("app.api.routes.chat.create_chat", new=AsyncMock(return_value={"id": "new-chat"})),
        patch("app.api.routes.chat.save_message", new=AsyncMock()),
        patch("app.api.routes.chat.attach_file_to_chat", new=AsyncMock()),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/chat/stream",
                json={"message": "What is the project name?", "file_id": "fake-id"},
            )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text
    # RAG metadata should appear in the finish event
    assert '"rag"' in response.text
    assert '"used": true' in response.text


@pytest.mark.asyncio
async def test_stream_file_context_fallback_used_when_no_file_id() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/chat/stream",
                json={
                    "message": "Summarise the file",
                    "file_context": {"filename": "a.txt", "content": "Hello world"},
                },
            )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_stream_with_file_id_falls_back_to_full_content_when_no_chunks() -> None:
    """When a file has no chunks (e.g. uploaded before migration 003), full content is used."""
    fake_file = {
        "id": "fake-id",
        "filename": "old.txt",
        "content": "Legacy content without chunks.",
    }
    with (
        patch("app.api.routes.chat.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chat.get_uploaded_file", new=AsyncMock(return_value=fake_file)),
        patch("app.api.routes.chat.get_chunks_for_file", new=AsyncMock(return_value=[])),
        patch("app.api.routes.chat.create_chat", new=AsyncMock(return_value={"id": "new-chat"})),
        patch("app.api.routes.chat.save_message", new=AsyncMock()),
        patch("app.api.routes.chat.attach_file_to_chat", new=AsyncMock()),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/chat/stream",
                json={"message": "What is in the file?", "file_id": "fake-id"},
            )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text
    # No RAG metadata when falling back to full content
    assert '"used": true' not in response.text
