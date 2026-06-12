from pydantic import BaseModel


class FileUploadResponse(BaseModel):
    file_id: str | None
    filename: str
    content_type: str
    size_bytes: int
    line_count: int
    char_count: int
    chunk_count: int = 0
    preview: str
    content: str


class ChatFileItem(BaseModel):
    id: str
    filename: str
    size_bytes: int
    line_count: int
    char_count: int
    preview: str | None
    created_at: str


class ChatFilesResponse(BaseModel):
    chat_id: str
    files: list[ChatFileItem]


class FileChunkItem(BaseModel):
    id: str
    chunk_index: int
    char_count: int
    token_estimate: int
    preview: str
    has_embedding: bool = False
    embedding_model: str | None = None


class FileChunksResponse(BaseModel):
    file_id: str
    chunks: list[FileChunkItem]
