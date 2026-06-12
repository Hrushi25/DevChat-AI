import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.database.chat_repository import (
    create_chat,
    get_messages,
    list_chats,
    save_message,
)
from app.services.database.supabase_client import is_persistence_enabled


# ── is_persistence_enabled ────────────────────────────────────────────────────


def test_persistence_disabled_by_default() -> None:
    # Verify that when ENABLE_PERSISTENCE=False and no Supabase URL are present,
    # is_persistence_enabled returns False — regardless of current env config.
    with patch("app.services.database.supabase_client._client", None):
        with patch("app.services.database.supabase_client.settings") as mock_cfg:
            mock_cfg.ENABLE_PERSISTENCE = False
            mock_cfg.SUPABASE_URL = ""
            mock_cfg.SUPABASE_SERVICE_ROLE_KEY = ""
            assert is_persistence_enabled() is False


# ── /api/chat and /api/chat/stream behave normally without Supabase ───────────


@pytest.mark.asyncio
async def test_chat_works_without_supabase() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/chat", json={"message": "Hello"})
    assert response.status_code == 200
    assert response.json()["reply"] == "Echo: Hello"
    assert response.json()["chat_id"] is None


@pytest.mark.asyncio
async def test_chat_stream_works_without_supabase() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/chat/stream", json={"message": "Hello"})
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_stream_finish_event_always_has_chat_id_field() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/chat/stream", json={"message": "Hello"})

    finish_event = next(
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and '"finish"' in line
    )
    # chat_id is always present in the finish event — null when persistence is off
    assert "chat_id" in finish_event
    assert finish_event["chat_id"] is None


# ── /api/chats and /api/chats/{id}/messages gracefully return empty ───────────


@pytest.mark.asyncio
async def test_list_chats_without_persistence_returns_empty() -> None:
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/chats")
    assert response.status_code == 200
    assert response.json() == {"chats": []}


@pytest.mark.asyncio
async def test_get_chat_messages_without_persistence_returns_empty() -> None:
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/chats/some-chat-id/messages")
    assert response.status_code == 200
    body = response.json()
    assert body["chat_id"] == "some-chat-id"
    assert body["messages"] == []


# ── Repository unit tests (mock Supabase client) ──────────────────────────────


@pytest.mark.asyncio
async def test_create_chat_calls_supabase() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.insert.return_value.execute.return_value.data = [
        {"id": "chat-abc", "user_id": "dev-user", "title": None, "created_at": "2024-01-01"}
    ]
    with patch("app.services.database.chat_repository.get_supabase_client", return_value=mock_client):
        result = await create_chat("dev-user")

    assert result["id"] == "chat-abc"
    mock_client.table.assert_called_with("chats")


@pytest.mark.asyncio
async def test_save_message_calls_supabase() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.insert.return_value.execute.return_value.data = [
        {"id": "msg-xyz", "chat_id": "chat-abc", "role": "user", "content": "Hello"}
    ]
    with patch("app.services.database.chat_repository.get_supabase_client", return_value=mock_client):
        result = await save_message("chat-abc", "user", "Hello")

    assert result["id"] == "msg-xyz"
    mock_client.table.assert_called_with("messages")


@pytest.mark.asyncio
async def test_save_message_with_usage_fields() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.insert.return_value.execute.return_value.data = [
        {"id": "msg-123", "chat_id": "chat-abc", "role": "assistant", "content": "Hi"}
    ]
    with patch("app.services.database.chat_repository.get_supabase_client", return_value=mock_client):
        result = await save_message(
            "chat-abc",
            "assistant",
            "Hi",
            usage={"input_tokens": 5, "output_tokens": 10, "total_tokens": 15, "estimated_cost": 0.0},
            model="gemini-2.5-flash",
            provider="gemini",
        )

    assert result["id"] == "msg-123"
    # Verify the insert was called with token fields
    insert_call_args = mock_client.table.return_value.insert.call_args[0][0]
    assert insert_call_args["input_tokens"] == 5
    assert insert_call_args["output_tokens"] == 10
    assert insert_call_args["model"] == "gemini-2.5-flash"
    assert insert_call_args["provider"] == "gemini"


@pytest.mark.asyncio
async def test_list_chats_calls_supabase() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value.data = [
        {"id": "chat-abc", "user_id": "dev-user"}
    ]
    with patch("app.services.database.chat_repository.get_supabase_client", return_value=mock_client):
        result = await list_chats("dev-user")

    assert len(result) == 1
    assert result[0]["id"] == "chat-abc"


@pytest.mark.asyncio
async def test_get_messages_calls_supabase() -> None:
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value.data = [
        {"id": "msg-1", "role": "user", "content": "Hello"},
        {"id": "msg-2", "role": "assistant", "content": "Echo: Hello"},
    ]
    with patch("app.services.database.chat_repository.get_supabase_client", return_value=mock_client):
        result = await get_messages("chat-abc")

    assert len(result) == 2
    assert result[0]["role"] == "user"
    assert result[1]["role"] == "assistant"


# ── Persistence enabled path (mocked Supabase) ────────────────────────────────


@pytest.mark.asyncio
async def test_chat_with_persistence_creates_chat_and_saves_messages() -> None:
    mock_client = MagicMock()
    # create_chat response
    mock_client.table.return_value.insert.return_value.execute.return_value.data = [
        {"id": "new-chat-id", "user_id": "dev-user", "title": None}
    ]

    with patch("app.services.database.supabase_client.settings") as mock_cfg:
        mock_cfg.ENABLE_PERSISTENCE = True
        mock_cfg.SUPABASE_URL = "https://fake.supabase.co"
        mock_cfg.SUPABASE_SERVICE_ROLE_KEY = "fake-service-key"
        mock_cfg.DEV_USER_ID = "dev-user"
        mock_cfg.DEFAULT_AI_PROVIDER = "local"
        mock_cfg.APP_ENV = "test"

        with patch("app.services.database.supabase_client._client", mock_client):
            with patch("app.api.routes.chat.is_persistence_enabled", return_value=True):
                with patch("app.api.routes.chat.create_chat", new_callable=AsyncMock) as mock_create:
                    with patch("app.api.routes.chat.save_message", new_callable=AsyncMock) as mock_save:
                        mock_create.return_value = {"id": "new-chat-id"}
                        mock_save.return_value = {"id": "msg-id"}

                        async with AsyncClient(
                            transport=ASGITransport(app=app), base_url="http://test"
                        ) as client:
                            response = await client.post(
                                "/api/chat", json={"message": "Hello"}
                            )

    assert response.status_code == 200
    assert response.json()["chat_id"] == "new-chat-id"
    assert mock_create.call_count == 1
    assert mock_save.call_count == 2  # user message + assistant message


@pytest.mark.asyncio
async def test_chat_stream_with_persistence_injects_chat_id_in_finish() -> None:
    with patch("app.api.routes.chat.is_persistence_enabled", return_value=True):
        with patch("app.api.routes.chat.create_chat", new_callable=AsyncMock) as mock_create:
            with patch("app.api.routes.chat.save_message", new_callable=AsyncMock) as mock_save:
                mock_create.return_value = {"id": "stream-chat-id"}
                mock_save.return_value = {"id": "msg-id"}

                async with AsyncClient(
                    transport=ASGITransport(app=app), base_url="http://test"
                ) as client:
                    response = await client.post(
                        "/api/chat/stream", json={"message": "Hello"}
                    )

    assert response.status_code == 200
    finish_event = next(
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and '"finish"' in line
    )
    assert finish_event["chat_id"] == "stream-chat-id"
