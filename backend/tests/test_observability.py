import os
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.observability.langsmith import configure_langsmith, is_langsmith_enabled


# ── configure_langsmith unit tests ────────────────────────────────────────────


def test_configure_langsmith_disabled_when_tracing_false() -> None:
    with patch("app.services.observability.langsmith.settings") as mock:
        mock.LANGSMITH_TRACING = False
        mock.LANGSMITH_API_KEY = "some-key"
        result = configure_langsmith()
    assert result["enabled"] is False
    assert result["project"] is None


def test_configure_langsmith_disabled_when_key_missing() -> None:
    with patch("app.services.observability.langsmith.settings") as mock:
        mock.LANGSMITH_TRACING = True
        mock.LANGSMITH_API_KEY = ""
        result = configure_langsmith()
    assert result["enabled"] is False
    assert result["project"] is None


def test_configure_langsmith_enabled_sets_env_vars() -> None:
    env_backup = {k: os.environ.pop(k, None) for k in (
        "LANGSMITH_TRACING", "LANGSMITH_API_KEY", "LANGSMITH_PROJECT", "LANGSMITH_ENDPOINT",
        "LANGCHAIN_TRACING_V2", "LANGCHAIN_API_KEY", "LANGCHAIN_PROJECT", "LANGCHAIN_ENDPOINT",
    )}
    try:
        with patch("app.services.observability.langsmith.settings") as mock:
            mock.LANGSMITH_TRACING = True
            mock.LANGSMITH_API_KEY = "test-key"
            mock.LANGSMITH_PROJECT = "test-project"
            mock.LANGSMITH_ENDPOINT = "https://api.smith.langchain.com"
            result = configure_langsmith()

        assert result["enabled"] is True
        assert result["project"] == "test-project"
        # Key must not appear in the return value
        assert "api_key" not in str(result).lower()
        assert "test-key" not in str(result)
        # Env vars are set for LangChain to pick up
        assert os.environ["LANGSMITH_TRACING"] == "true"
        assert os.environ["LANGCHAIN_TRACING_V2"] == "true"
    finally:
        for k, v in env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_configure_langsmith_return_does_not_contain_api_key() -> None:
    with patch("app.services.observability.langsmith.settings") as mock:
        mock.LANGSMITH_TRACING = True
        mock.LANGSMITH_API_KEY = "super-secret-key-xyz"
        mock.LANGSMITH_PROJECT = "devtalk-ai-local"
        mock.LANGSMITH_ENDPOINT = "https://api.smith.langchain.com"
        result = configure_langsmith()
    assert "super-secret-key-xyz" not in str(result)


# ── /observability/status endpoint tests ─────────────────────────────────────


@pytest.mark.asyncio
async def test_observability_status_returns_200() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/observability/status")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_observability_status_shape() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/observability/status")
    body = response.json()
    assert "langsmith" in body
    assert "enabled" in body["langsmith"]
    assert "project" in body["langsmith"]


@pytest.mark.asyncio
async def test_observability_status_does_not_expose_api_key() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/observability/status")
    body_text = response.text
    assert "api_key" not in body_text.lower()
    assert "LANGSMITH_API_KEY" not in body_text
    # No value resembling a real key (long alphanumeric string)
    assert "sk-" not in body_text


@pytest.mark.asyncio
async def test_observability_status_disabled_without_env_vars() -> None:
    # In the test environment no LangSmith vars are configured.
    env_backup = os.environ.pop("LANGSMITH_TRACING", None)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/observability/status")
        assert response.json()["langsmith"]["enabled"] is False
    finally:
        if env_backup is not None:
            os.environ["LANGSMITH_TRACING"] = env_backup
