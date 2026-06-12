from typing import Literal

from pydantic import BaseModel, field_validator

ProviderName = Literal["local", "gemini"]

_MAX_FILE_CONTEXT_CHARS = 1_000_000


class FileContext(BaseModel):
    filename: str
    content: str

    @field_validator("filename")
    @classmethod
    def filename_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("filename must not be empty")
        return v

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("content must not be empty")
        if len(v) > _MAX_FILE_CONTEXT_CHARS:
            raise ValueError(
                f"content exceeds maximum length of {_MAX_FILE_CONTEXT_CHARS:,} characters"
            )
        return v


class MessageItem(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str

    @field_validator("content")
    @classmethod
    def content_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("content must not be empty")
        return v


class ChatRequest(BaseModel):
    message: str
    provider: ProviderName | None = None
    messages: list[MessageItem] | None = None
    chat_id: str | None = None
    file_id: str | None = None
    file_context: FileContext | None = None
    rag_top_k: int = 4

    @field_validator("message")
    @classmethod
    def message_must_not_be_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("message must not be empty")
        return v


class UsageInfo(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    provider: str = "local"
    model: str = "echo-simulator"
    estimated_cost: float = 0.0


class ChatResponse(BaseModel):
    reply: str
    usage: UsageInfo
    chat_id: str | None = None
    sources: list[dict] = []
    rag: dict | None = None
    github_context: dict | None = None
    tools_used: list[str] = []


class RenameChatRequest(BaseModel):
    title: str

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("title must not be empty")
        return v.strip()
