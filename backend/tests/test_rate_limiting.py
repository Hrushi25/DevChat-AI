"""
Tests for rate limiting and budget controls.
All DB calls are mocked — no real Supabase credentials required.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# ── Usage summary route ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_usage_summary_returns_200_when_disabled() -> None:
    """Usage summary works even when rate limiting and persistence are off."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/usage/summary")
    assert res.status_code == 200
    data = res.json()
    assert "user_id" in data
    assert "today" in data
    assert "limits" in data
    assert "rate_limiting_enabled" in data


@pytest.mark.asyncio
async def test_usage_summary_shape() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/usage/summary")
    data = res.json()
    today = data["today"]
    assert "messages" in today
    assert "input_tokens" in today
    assert "output_tokens" in today
    assert "total_tokens" in today
    assert "estimated_cost" in today
    limits = data["limits"]
    assert "daily_message_limit" in limits
    assert "daily_token_limit" in limits
    assert "daily_cost_limit" in limits


@pytest.mark.asyncio
async def test_usage_summary_returns_zeros_without_persistence() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.get("/api/usage/summary")
    today = res.json()["today"]
    assert today["messages"] == 0
    assert today["total_tokens"] == 0
    assert today["estimated_cost"] == 0.0


# ── Rate limiting disabled (default) ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_not_blocked_when_rate_limiting_disabled() -> None:
    """With ENABLE_RATE_LIMITING=false (default), chat proceeds normally."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post("/api/chat", json={"message": "hello", "provider": "local"})
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_stream_not_blocked_when_rate_limiting_disabled() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/chat/stream", json={"message": "hello", "provider": "local"}
        )
    assert res.status_code == 200


# ── 429 response shape ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_chat_returns_429_when_message_limit_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_messages",
        "message": "Daily message limit of 100 exceeded",
    }
    with patch(
        "app.api.routes.chat.check_chat_message_limit",
        new=AsyncMock(return_value=denied),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post("/api/chat", json={"message": "hello", "provider": "local"})
    assert res.status_code == 429
    detail = res.json()["detail"]
    assert detail["error"] == "rate_limit_exceeded"
    assert detail["limit_type"] == "daily_messages"
    assert "message" in detail


@pytest.mark.asyncio
async def test_chat_returns_429_when_budget_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_tokens",
        "message": "Daily token limit of 200,000 exceeded",
    }
    with (
        patch(
            "app.api.routes.chat.check_chat_message_limit",
            new=AsyncMock(return_value={"allowed": True}),
        ),
        patch(
            "app.api.routes.chat.check_daily_budget",
            new=AsyncMock(return_value=denied),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post("/api/chat", json={"message": "hello", "provider": "local"})
    assert res.status_code == 429
    detail = res.json()["detail"]
    assert detail["limit_type"] == "daily_tokens"


@pytest.mark.asyncio
async def test_stream_returns_429_when_message_limit_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_messages",
        "message": "Daily message limit exceeded",
    }
    with patch(
        "app.api.routes.chat.check_chat_message_limit",
        new=AsyncMock(return_value=denied),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/chat/stream", json={"message": "hello", "provider": "local"}
            )
    assert res.status_code == 429


@pytest.mark.asyncio
async def test_file_upload_returns_429_when_limit_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_file_uploads",
        "message": "Daily file upload limit of 20 exceeded",
    }
    with patch(
        "app.api.routes.files.check_file_upload_limit",
        new=AsyncMock(return_value=denied),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/files/upload",
                files={"file": ("test.txt", b"hello world", "text/plain")},
            )
    assert res.status_code == 429
    detail = res.json()["detail"]
    assert detail["error"] == "rate_limit_exceeded"
    assert detail["limit_type"] == "daily_file_uploads"


@pytest.mark.asyncio
async def test_import_folder_returns_429_when_limit_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_repo_imports",
        "message": "Daily repo import limit of 5 exceeded",
    }
    with patch(
        "app.api.routes.github.check_repo_import_limit",
        new=AsyncMock(return_value=denied),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/import-folder",
                json={"token": "ghp_fake", "owner": "o", "repo": "r"},
            )
    assert res.status_code == 429
    detail = res.json()["detail"]
    assert detail["error"] == "rate_limit_exceeded"


@pytest.mark.asyncio
async def test_index_repo_returns_429_when_limit_exceeded() -> None:
    denied = {
        "allowed": False,
        "limit_type": "daily_repo_imports",
        "message": "Daily repo import limit exceeded",
    }
    with patch(
        "app.api.routes.github.check_repo_import_limit",
        new=AsyncMock(return_value=denied),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/index-repo",
                json={"token": "ghp_fake", "owner": "o", "repo": "r"},
            )
    assert res.status_code == 429


# ── Usage logging ──────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_usage_log_does_not_expose_secrets() -> None:
    """log_usage must never include token or secret values in the DB row."""
    from app.services.limits.budget_tracker import log_usage

    captured_rows: list[dict] = []

    mock_client = MagicMock()
    mock_client.table.return_value.insert.return_value.execute.return_value = MagicMock(
        data=[{"id": "fake-id"}]
    )

    def _capture_insert(row: dict) -> MagicMock:
        captured_rows.append(row)
        return mock_client.table.return_value.insert.return_value

    mock_client.table.return_value.insert.side_effect = _capture_insert

    with (
        patch("app.services.limits.budget_tracker.get_supabase_client", return_value=mock_client),
        patch("app.services.limits.budget_tracker.is_persistence_enabled", return_value=True),
    ):
        await log_usage(
            user_id="dev-user",
            route="/api/chat",
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
            estimated_cost=0.001,
        )

    assert len(captured_rows) == 1
    row = captured_rows[0]
    # Never log secrets — check for exact dangerous key names
    secret_keys = {"api_key", "secret", "password", "github_token", "token", "auth_token"}
    assert not secret_keys.intersection(row.keys())


@pytest.mark.asyncio
async def test_usage_log_is_skipped_when_persistence_disabled() -> None:
    """log_usage must not make any DB call when persistence is off."""
    from app.services.limits.budget_tracker import log_usage

    mock_client = MagicMock()
    with (
        patch("app.services.limits.budget_tracker.get_supabase_client", return_value=mock_client),
        patch("app.services.limits.budget_tracker.is_persistence_enabled", return_value=False),
    ):
        await log_usage(user_id="dev-user", route="/api/chat", total_tokens=100)

    mock_client.table.assert_not_called()


# ── Rate limiter unit ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_check_message_limit_passes_when_rate_limiting_disabled() -> None:
    from app.services.limits.rate_limiter import check_chat_message_limit

    with patch("app.services.limits.rate_limiter.settings") as mock_settings:
        mock_settings.ENABLE_RATE_LIMITING = False
        result = await check_chat_message_limit("dev-user")

    assert result["allowed"] is True


@pytest.mark.asyncio
async def test_check_message_limit_passes_when_persistence_disabled() -> None:
    from app.services.limits.rate_limiter import check_chat_message_limit

    with (
        patch("app.services.limits.rate_limiter.settings") as mock_settings,
        patch("app.services.limits.rate_limiter.is_persistence_enabled", return_value=False),
    ):
        mock_settings.ENABLE_RATE_LIMITING = True
        result = await check_chat_message_limit("dev-user")

    assert result["allowed"] is True


@pytest.mark.asyncio
async def test_check_message_limit_denied_when_count_at_limit() -> None:
    from app.services.limits.rate_limiter import check_chat_message_limit

    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.eq.return_value.gte.return_value.execute.return_value = MagicMock(count=100)

    with (
        patch("app.services.limits.rate_limiter.settings") as mock_settings,
        patch("app.services.limits.rate_limiter.is_persistence_enabled", return_value=True),
        patch("app.services.limits.rate_limiter.get_supabase_client", return_value=mock_client),
    ):
        mock_settings.ENABLE_RATE_LIMITING = True
        mock_settings.DAILY_MESSAGE_LIMIT = 100
        result = await check_chat_message_limit("dev-user")

    assert result["allowed"] is False
    assert result["limit_type"] == "daily_messages"
    assert "message" in result
