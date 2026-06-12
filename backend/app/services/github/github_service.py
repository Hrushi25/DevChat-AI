import pathlib
from typing import Any

from app.services.github.github_client import (
    get_file_content,
    get_repository_tree,
    list_repositories,
)

# Full list of extensions supported for GitHub import.
# Also used by github_mcp.py for folder/repo indexing.
SUPPORTED_EXTENSIONS: set[str] = {
    ".txt", ".md", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".json", ".csv", ".yaml", ".yml", ".html", ".css",
    ".scss", ".sql", ".sh", ".dockerfile", ".toml", ".ini",
}
# Filenames with no extension (or non-standard extensions) that are valid text.
SUPPORTED_NAMES: frozenset[str] = frozenset({
    "dockerfile", ".dockerfile", ".env.example",
})

MAX_FILE_SIZE = 1 * 1024 * 1024  # 1 MB
PREVIEW_CHARS = 1000


def is_supported(name: str, size: int) -> bool:
    """Return True if the file name and size pass the import allow-list."""
    lower = name.lower()
    ext = pathlib.Path(lower).suffix
    return (lower in SUPPORTED_NAMES or ext in SUPPORTED_EXTENSIONS) and size <= MAX_FILE_SIZE


async def fetch_repositories(token: str, per_page: int = 50) -> list[dict[str, Any]]:
    raw = await list_repositories(token, per_page=per_page)
    return [
        {
            "owner": r["owner"]["login"],
            "name": r["name"],
            "full_name": r["full_name"],
            "default_branch": r.get("default_branch", "main"),
            "private": r["private"],
            "html_url": r["html_url"],
        }
        for r in raw
    ]


async def fetch_tree(
    token: str, owner: str, repo: str, branch: str = "main", path: str = ""
) -> list[dict[str, Any]]:
    raw = await get_repository_tree(token, owner, repo, branch, path)
    items = []
    for entry in raw:
        entry_type = "dir" if entry["type"] == "dir" else "file"
        size = entry.get("size") or 0
        items.append({
            "name": entry["name"],
            "path": entry["path"],
            "type": entry_type,
            "size": size,
            "supported": entry_type == "file" and is_supported(entry["name"], size),
        })
    return sorted(items, key=lambda x: (x["type"] == "file", x["name"].lower()))


async def fetch_file(
    token: str, owner: str, repo: str, path: str, branch: str = "main"
) -> dict[str, Any]:
    name = pathlib.Path(path).name
    if not is_supported(name, MAX_FILE_SIZE):
        raise ValueError(f"File type not supported for import: '{name}'")

    text, size = await get_file_content(token, owner, repo, path, branch)
    return {
        "filename": name,
        "content_type": "text/plain",
        "size_bytes": size or len(text.encode("utf-8")),
        "line_count": len(text.splitlines()),
        "char_count": len(text),
        "preview": text[:PREVIEW_CHARS],
        "content": text,
    }
