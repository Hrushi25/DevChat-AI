"""
Tests for chat management endpoints: rename and delete.
"""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# ── PATCH /api/chats/{chat_id} ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_rename_chat_without_persistence_returns_title() -> None:
    """When persistence is disabled, rename always returns the new title."""
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.patch(
                "/api/chats/chat-123",
                json={"title": "My renamed chat"},
            )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "My renamed chat"
    assert data["id"] == "chat-123"


@pytest.mark.asyncio
async def test_rename_chat_with_persistence_calls_repository() -> None:
    mock_row = {"id": "chat-123", "title": "New Name", "user_id": "dev-user"}
    with (
        patch("app.api.routes.chats.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chats.rename_chat", new=AsyncMock(return_value=mock_row)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.patch(
                "/api/chats/chat-123",
                json={"title": "New Name"},
            )
    assert response.status_code == 200
    assert response.json()["title"] == "New Name"


@pytest.mark.asyncio
async def test_rename_chat_not_found_returns_404() -> None:
    with (
        patch("app.api.routes.chats.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chats.rename_chat", new=AsyncMock(return_value=None)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.patch(
                "/api/chats/nonexistent",
                json={"title": "New Name"},
            )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_rename_chat_with_empty_title_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.patch(
            "/api/chats/chat-123",
            json={"title": "   "},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_rename_chat_strips_whitespace() -> None:
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.patch(
                "/api/chats/chat-1",
                json={"title": "  trimmed  "},
            )
    assert response.status_code == 200
    assert response.json()["title"] == "trimmed"


# ── DELETE /api/chats/{chat_id} ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_chat_without_persistence_returns_deleted() -> None:
    with patch("app.api.routes.chats.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/chats/chat-999")
    assert response.status_code == 200
    assert response.json() == {"deleted": True}


@pytest.mark.asyncio
async def test_delete_chat_with_persistence_calls_repository() -> None:
    with (
        patch("app.api.routes.chats.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chats.delete_chat", new=AsyncMock(return_value=True)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/chats/chat-123")
    assert response.status_code == 200
    assert response.json()["deleted"] is True


@pytest.mark.asyncio
async def test_delete_chat_not_found_returns_404() -> None:
    with (
        patch("app.api.routes.chats.is_persistence_enabled", return_value=True),
        patch("app.api.routes.chats.delete_chat", new=AsyncMock(return_value=False)),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/chats/nonexistent")
    assert response.status_code == 404
