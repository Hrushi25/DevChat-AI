import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# --- /api/chat (non-streaming) ---


@pytest.mark.asyncio
async def test_chat_echo() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Hello"})
    assert response.status_code == 200
    assert response.json()["reply"] == "Echo: Hello"


@pytest.mark.asyncio
async def test_chat_usage_fields() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Hello"})
    usage = response.json()["usage"]
    assert usage["input_tokens"] > 0
    assert usage["output_tokens"] > 0
    assert usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"]
    assert usage["provider"] == "local"
    assert usage["model"] == "echo-simulator"
    assert usage["estimated_cost"] == 0


@pytest.mark.asyncio
async def test_chat_with_explicit_local_provider() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Hello", "provider": "local"})
    assert response.status_code == 200
    assert response.json()["usage"]["provider"] == "local"


@pytest.mark.asyncio
async def test_chat_invalid_provider_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "Hello", "provider": "openai"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_empty_message_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": ""})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_whitespace_message_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={"message": "   "})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_missing_message_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat", json={})
    assert response.status_code == 422


# --- /api/chat/stream ---


@pytest.mark.asyncio
async def test_chat_stream_returns_200() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "Hello"})
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]


@pytest.mark.asyncio
async def test_chat_stream_contains_text_delta() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "Hello"})
    assert '"type": "text-delta"' in response.text
    assert '"content"' in response.text


@pytest.mark.asyncio
async def test_chat_stream_contains_finish_event() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "Hello"})
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_chat_stream_empty_message_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": ""})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_stream_with_explicit_local_provider() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "Hello", "provider": "local"})
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_chat_stream_finish_includes_usage() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/chat/stream", json={"message": "Hello"})
    finish_event = next(
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ") and '"finish"' in line
    )
    assert "usage" in finish_event
    usage = finish_event["usage"]
    assert usage["input_tokens"] > 0
    assert usage["output_tokens"] > 0
    assert usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"]
    assert usage["provider"] == "local"
    assert usage["model"] == "echo-simulator"
    assert usage["estimated_cost"] == 0


# --- Gemini provider (mocked via LangChain) ---


def _mock_gemini_settings(mock_settings: MagicMock) -> None:
    mock_settings.GEMINI_API_KEY = "test-key"
    mock_settings.GEMINI_MODEL = "gemini-2.5-flash"


@pytest.mark.asyncio
async def test_chat_gemini_provider_returns_reply() -> None:
    mock_response = MagicMock()
    mock_response.content = "Hello from Gemini"
    mock_response.usage_metadata = {"input_tokens": 5, "output_tokens": 10, "total_tokens": 15}

    with patch("app.services.ai_providers.gemini_provider.settings") as mock_settings:
        _mock_gemini_settings(mock_settings)
        with patch("app.services.ai_providers.gemini_provider.ChatGoogleGenerativeAI") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/api/chat", json={"message": "Hi", "provider": "gemini"})

    assert response.status_code == 200
    data = response.json()
    assert data["reply"] == "Hello from Gemini"
    assert data["usage"]["provider"] == "gemini"
    assert data["usage"]["model"] == "gemini-2.5-flash"
    assert data["usage"]["input_tokens"] == 5
    assert data["usage"]["output_tokens"] == 10
    assert data["usage"]["total_tokens"] == 15


@pytest.mark.asyncio
async def test_chat_gemini_no_key_returns_503() -> None:
    with patch("app.services.ai_providers.gemini_provider.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/chat", json={"message": "Hi", "provider": "gemini"})

    assert response.status_code == 503
    assert "not configured" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chat_stream_gemini_no_key_yields_error_event() -> None:
    # Streaming always returns 200 — provider errors travel as SSE error events.
    with patch("app.services.ai_providers.gemini_provider.settings") as mock_settings:
        mock_settings.GEMINI_API_KEY = ""
        mock_settings.GEMINI_MODEL = "gemini-2.5-flash"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/chat/stream", json={"message": "Hi", "provider": "gemini"})

    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert '"type": "finish"' in response.text


# --- Conversation history (messages array) ---


@pytest.mark.asyncio
async def test_chat_accepts_messages_array() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat",
            json={
                "message": "What did I say?",
                "messages": [
                    {"role": "user", "content": "Hello there"},
                    {"role": "assistant", "content": "Echo: Hello there"},
                    {"role": "user", "content": "What did I say?"},
                ],
            },
        )
    assert response.status_code == 200
    assert response.json()["reply"] == "Echo: What did I say?"


@pytest.mark.asyncio
async def test_chat_stream_accepts_messages_array() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat/stream",
            json={
                "message": "What did I say?",
                "messages": [
                    {"role": "user", "content": "Hello there"},
                    {"role": "assistant", "content": "Echo: Hello there"},
                    {"role": "user", "content": "What did I say?"},
                ],
            },
        )
    assert response.status_code == 200
    assert '"type": "finish"' in response.text


@pytest.mark.asyncio
async def test_chat_invalid_role_in_messages_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat",
            json={
                "message": "Hello",
                "messages": [{"role": "robot", "content": "beep boop"}],
            },
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_empty_content_in_messages_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/chat",
            json={
                "message": "Hello",
                "messages": [{"role": "user", "content": ""}],
            },
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_gemini_passes_conversation_history() -> None:
    from langchain_core.messages import AIMessage, HumanMessage

    mock_response = MagicMock()
    mock_response.content = "Your name is Hrishikesh."
    mock_response.usage_metadata = None

    with patch("app.services.ai_providers.gemini_provider.settings") as mock_settings:
        _mock_gemini_settings(mock_settings)
        with patch("app.services.ai_providers.gemini_provider.ChatGoogleGenerativeAI") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post(
                    "/api/chat",
                    json={
                        "message": "What is my name?",
                        "provider": "gemini",
                        "messages": [
                            {"role": "user", "content": "My name is Hrishikesh."},
                            {"role": "assistant", "content": "Got it!"},
                            {"role": "user", "content": "What is my name?"},
                        ],
                    },
                )

    assert response.status_code == 200
    assert response.json()["reply"] == "Your name is Hrishikesh."

    # Verify Gemini received all 3 messages, not just the latest one
    lc_messages = MockLLM.return_value.ainvoke.call_args[0][0]
    assert len(lc_messages) == 3
    assert isinstance(lc_messages[0], HumanMessage)
    assert isinstance(lc_messages[1], AIMessage)
    assert isinstance(lc_messages[2], HumanMessage)
    assert lc_messages[0].content == "My name is Hrishikesh."
