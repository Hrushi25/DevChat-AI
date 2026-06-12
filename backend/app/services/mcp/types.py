from typing import Any, Literal, TypedDict


class GitHubRepository(TypedDict):
    owner: str
    name: str
    full_name: str
    default_branch: str
    private: bool
    html_url: str


class GitHubTreeItem(TypedDict):
    name: str
    path: str
    type: str  # "file" | "dir"
    size: int
    supported: bool


class GitHubFileContent(TypedDict):
    filename: str
    content_type: str
    size_bytes: int
    line_count: int
    char_count: int
    preview: str
    content: str


class GitHubImportedFile(TypedDict):
    file_id: str | None
    filename: str
    path: str
    chunk_count: int


class GitHubSkippedItem(TypedDict):
    path: str
    reason: Literal["unsupported_type", "too_large", "ignored_folder", "binary"]


class GitHubImportResult(TypedDict):
    imported_count: int
    skipped_count: int
    files: list[GitHubImportedFile]
    skipped: list[GitHubSkippedItem]


class GitHubMCPToolResult(TypedDict):
    tool_name: str
    success: bool
    data: Any
    error: str | None
