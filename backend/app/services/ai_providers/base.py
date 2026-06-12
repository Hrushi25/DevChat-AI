from abc import ABC, abstractmethod
from typing import AsyncIterator

from app.schemas.chat import MessageItem, UsageInfo


class ProviderError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.status_code = status_code


class ProviderResponse:
    def __init__(self, text: str, usage: UsageInfo) -> None:
        self.text = text
        self.usage = usage


class BaseAIProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str: ...

    @property
    @abstractmethod
    def model_name(self) -> str: ...

    @abstractmethod
    async def generate_reply(
        self, message: str, messages: list[MessageItem] | None = None
    ) -> ProviderResponse: ...

    @abstractmethod
    def stream_reply(
        self, message: str, messages: list[MessageItem] | None = None
    ) -> AsyncIterator[str]: ...
