from typing import Any, Literal

from pydantic import BaseModel


class RepoListRequest(BaseModel):
    token: str
    per_page: int = 50


class RepoItem(BaseModel):
    owner: str
    name: str
    full_name: str
    default_branch: str
    private: bool
    html_url: str


class RepoListResponse(BaseModel):
    repositories: list[RepoItem]


class TreeRequest(BaseModel):
    token: str
    owner: str
    repo: str
    branch: str = "main"
    path: str = ""


class TreeItem(BaseModel):
    name: str
    path: str
    type: str  # "file" | "dir"
    size: int
    supported: bool


class TreeResponse(BaseModel):
    owner: str
    repo: str
    branch: str
    path: str
    items: list[TreeItem]


class ImportFileRequest(BaseModel):
    token: str
    owner: str
    repo: str
    branch: str = "main"
    path: str
    chat_id: str | None = None


class ImportFileResponse(BaseModel):
    file_id: str | None
    filename: str
    content_type: str
    size_bytes: int
    line_count: int
    char_count: int
    chunk_count: int = 0
    preview: str
    content: str
    source: str = "github"
    owner: str
    repo: str
    branch: str
    path: str


# ── Folder import ──────────────────────────────────────────────────────────────

class ImportFolderRequest(BaseModel):
    token: str
    owner: str
    repo: str
    branch: str = "main"
    path: str = ""
    chat_id: str | None = None
    max_files: int = 25


class ImportedFileItem(BaseModel):
    file_id: str | None
    filename: str
    path: str
    chunk_count: int


class SkippedFileItem(BaseModel):
    path: str
    reason: Literal["unsupported_type", "too_large", "ignored_folder", "binary"]


class ImportFolderResponse(BaseModel):
    imported_count: int
    skipped_count: int
    files: list[ImportedFileItem]
    skipped: list[SkippedFileItem]


# ── Repo index ────────────────────────────────────────────────────────────────

class IndexRepoRequest(BaseModel):
    token: str
    owner: str
    repo: str
    branch: str = "main"
    chat_id: str | None = None
    max_files: int = 50


# Same response shape as ImportFolderResponse
IndexRepoResponse = ImportFolderResponse


# ── Generic MCP tool dispatch ─────────────────────────────────────────────────

class MCPToolRequest(BaseModel):
    tool_name: str
    token: str
    args: dict[str, Any] = {}


class MCPToolResponse(BaseModel):
    tool_name: str
    success: bool
    data: Any = None
    error: str | None = None
