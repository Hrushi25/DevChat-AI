from typing import AsyncIterator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings
from app.schemas.chat import MessageItem, UsageInfo
from app.services.ai_providers.base import BaseAIProvider, ProviderError, ProviderResponse
from app.services.token_usage import build_usage

# Sentinel attribute checked by the graph to detect tool-capable providers.
SUPPORTS_NATIVE_TOOL_CALLING = True


def _to_lc_messages(message: str, messages: list[MessageItem] | None) -> list[BaseMessage]:
    """Convert conversation history to LangChain message objects.

    Falls back to a single HumanMessage when no history is provided.
    """
    if not messages:
        return [HumanMessage(content=message)]
    result: list[BaseMessage] = []
    for m in messages:
        if m.role == "system":
            result.append(SystemMessage(content=m.content))
        elif m.role == "assistant":
            result.append(AIMessage(content=m.content))
        else:
            result.append(HumanMessage(content=m.content))
    return result


class GeminiProvider(BaseAIProvider):
    def __init__(self) -> None:
        self._api_key = settings.GEMINI_API_KEY
        self._model = settings.GEMINI_MODEL

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model

    def _require_llm(self) -> ChatGoogleGenerativeAI:
        if not self._api_key:
            raise ProviderError("Gemini API key not configured", status_code=503)
        return ChatGoogleGenerativeAI(model=self._model, google_api_key=self._api_key)

    def get_llm(self) -> ChatGoogleGenerativeAI:
        """Return a bare LLM instance. Used by the graph to bind tools for native tool calling."""
        return self._require_llm()

    async def stream_with_lc_messages(
        self, lc_messages: list[BaseMessage]
    ) -> AsyncIterator[str]:
        """Stream text chunks from a pre-built LangChain message sequence.

        Used in the native tool calling second pass where the message list
        already contains AIMessage (with tool_calls) and ToolMessages.
        """
        llm = self._require_llm()
        try:
            async for chunk in llm.astream(lc_messages):
                if chunk.content:
                    yield str(chunk.content)
        except Exception as exc:
            raise ProviderError(f"Gemini streaming failed: {type(exc).__name__}") from exc

    async def generate_reply(
        self, message: str, messages: list[MessageItem] | None = None
    ) -> ProviderResponse:
        llm = self._require_llm()
        lc_messages = _to_lc_messages(message, messages)
        try:
            response = await llm.ainvoke(lc_messages)
        except Exception as exc:
            raise ProviderError(f"Gemini request failed: {type(exc).__name__}") from exc
        text = str(response.content)
        usage = self._extract_usage(message, text, response)
        return ProviderResponse(text=text, usage=usage)

    def stream_reply(
        self, message: str, messages: list[MessageItem] | None = None
    ) -> AsyncIterator[str]:
        llm = self._require_llm()
        return self._stream(message, messages, llm)

    async def _stream(
        self,
        message: str,
        messages: list[MessageItem] | None,
        llm: ChatGoogleGenerativeAI,
    ) -> AsyncIterator[str]:
        lc_messages = _to_lc_messages(message, messages)
        try:
            async for chunk in llm.astream(lc_messages):
                if chunk.content:
                    yield str(chunk.content)
        except Exception as exc:
            raise ProviderError(f"Gemini streaming failed: {type(exc).__name__}") from exc

    def _extract_usage(self, message: str, text: str, response: BaseMessage) -> UsageInfo:
        meta = response.usage_metadata
        if meta is not None:
            return UsageInfo(
                input_tokens=meta.get("input_tokens", 0),
                output_tokens=meta.get("output_tokens", 0),
                total_tokens=meta.get("total_tokens", 0),
                provider=self.provider_name,
                model=self._model,
            )
        return build_usage(message, text, self.provider_name, self._model)
