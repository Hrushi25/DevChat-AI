import asyncio
from typing import AsyncIterator

from app.schemas.chat import MessageItem
from app.services.ai_providers.base import BaseAIProvider, ProviderResponse
from app.services.token_usage import build_usage

_PROVIDER = "local"
_MODEL = "echo-simulator"


class LocalProvider(BaseAIProvider):
    @property
    def provider_name(self) -> str:
        return _PROVIDER

    @property
    def model_name(self) -> str:
        return _MODEL

    async def generate_reply(
        self, message: str, _messages: list[MessageItem] | None = None
    ) -> ProviderResponse:
        reply = f"Echo: {message}"
        return ProviderResponse(text=reply, usage=build_usage(message, reply, _PROVIDER, _MODEL))

    def stream_reply(
        self, message: str, _messages: list[MessageItem] | None = None
    ) -> AsyncIterator[str]:
        return self._stream(message)

    async def _stream(self, message: str) -> AsyncIterator[str]:
        reply = f"Echo: {message}"
        for word in reply.split():
            yield word + " "
            await asyncio.sleep(0.05)
