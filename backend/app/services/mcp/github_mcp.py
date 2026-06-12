"""
MCP-style GitHub tool layer.

This module is the authoritative orchestration layer for all GitHub import
operations. It sits above the low-level REST client (github_client.py) and
the single-file helper (github_service.py), adding:
  - Recursive folder walking with ignored-folder and extension filtering
  - Batch file import with max_files limits
  - Full persistence pipeline (file record + chunks + optional embeddings)
  - Clean typed return shapes (GitHubImportResult, GitHubMCPToolResult)

Design note: this is an *internal* MCP-style layer — it mirrors the shape of
real MCP tool calls so the implementation can be wrapped by a real MCP server
later without rewriting business logic.
"""
import logging
import pathlib
from collections import deque
from typing import Any

from app.core.config import settings
from app.services.database.file_chunk_repository import save_file_chunks
from app.services.database.file_repository import save_uploaded_file
from app.services.database.supabase_client import is_persistence_enabled
from app.services.github.github_client import get_repository_tree
from app.services.github.github_service import (
    fetch_file,
    fetch_repositories,
    fetch_tree,
    is_supported,
)
from app.services.mcp.types import (
    GitHubImportResult,
    GitHubImportedFile,
    GitHubMCPToolResult,
    GitHubSkippedItem,
)
from app.services.rag.chunker import chunk_text

logger = logging.getLogger(__name__)

# Folders that are always skipped during recursive walks.
IGNORED_FOLDERS: frozenset[str] = frozenset({
    "node_modules", ".git", ".next", "dist", "build",
    "coverage", ".venv", "venv", "__pycache__", ".pytest_cache",
})

MAX_FILE_SIZE = 1 * 1024 * 1024  # 1 MB
PREVIEW_CHARS = 1000


# ── Internal helpers ───────────────────────────────────────────────────────────

def _ext_supported(name: str) -> bool:
    """Extension-only check (no size check) — used during tree walk."""
    lower = name.lower()
    ext = pathlib.Path(lower).suffix
    return is_supported(lower, 0)  # pass size=0 so only extension is tested


async def _collect_importable_files(
    token: str,
    owner: str,
    repo: str,
    branch: str,
    root_path: str,
    max_files: int,
) -> tuple[list[dict[str, Any]], list[GitHubSkippedItem]]:
    """
    BFS walk of a GitHub directory tree.

    Walks directories breadth-first, skipping IGNORED_FOLDERS and unsupported
    file types. Stops collecting when max_files is reached (remaining items are
    silently not visited — only type/size failures are recorded as skipped).

    Returns (to_import, skipped):
      to_import — list of {"path", "name", "size"} dicts
      skipped   — list of GitHubSkippedItem
    """
    queue: deque[str] = deque([root_path])
    to_import: list[dict[str, Any]] = []
    skipped: list[GitHubSkippedItem] = []

    while queue and len(to_import) < max_files:
        path = queue.popleft()
        try:
            items = await get_repository_tree(token, owner, repo, branch, path)
        except Exception as exc:
            logger.warning("Cannot list %s/%s path=%r: %s", owner, repo, path, exc)
            continue

        for item in items:
            if len(to_import) >= max_files:
                break

            name: str = item["name"]
            item_path: str = item["path"]
            entry_type: str = item.get("type", "file")

            if entry_type == "dir":
                if name.lower() in IGNORED_FOLDERS:
                    skipped.append({"path": item_path, "reason": "ignored_folder"})
                else:
                    queue.append(item_path)
            else:
                size: int = item.get("size") or 0
                if size > MAX_FILE_SIZE:
                    skipped.append({"path": item_path, "reason": "too_large"})
                elif not _ext_supported(name):
                    skipped.append({"path": item_path, "reason": "unsupported_type"})
                else:
                    to_import.append({"path": item_path, "name": name, "size": size})

    return to_import, skipped


async def _persist_file(
    file_data: dict[str, Any],
    owner: str,
    repo: str,
    branch: str,
    path: str,
    chat_id: str | None,
    user_id: str,
) -> tuple[str | None, int]:
    """
    Save a fetched file and its chunks to Supabase. Returns (file_id, chunk_count).
    No-op when persistence is disabled.
    """
    if not is_persistence_enabled():
        return None, 0

    source_url = f"https://github.com/{owner}/{repo}/blob/{branch}/{path}"
    saved = await save_uploaded_file(
        user_id=user_id,
        filename=file_data["filename"],
        content_type=file_data["content_type"],
        size_bytes=file_data["size_bytes"],
        line_count=file_data["line_count"],
        char_count=file_data["char_count"],
        content=file_data["content"],
        preview=file_data["preview"],
        chat_id=chat_id,
        source="github",
        source_owner=owner,
        source_repo=repo,
        source_branch=branch,
        source_path=path,
        source_url=source_url,
    )
    file_id: str = saved["id"]

    chunks = chunk_text(file_data["content"])
    if not chunks:
        return file_id, 0

    embeddings: list[list[float]] | None = None
    embedding_model_name: str | None = None

    if settings.ENABLE_VECTOR_RAG:
        try:
            from app.services.rag.embeddings import generate_embedding

            embeddings = [generate_embedding(chunk) for chunk in chunks]
            embedding_model_name = settings.GEMINI_EMBEDDING_MODEL
        except Exception as exc:
            logger.warning(
                "Embedding generation failed during GitHub import of %s: %s", path, exc
            )

    await save_file_chunks(
        file_id=file_id,
        user_id=user_id,
        chat_id=chat_id,
        chunks=chunks,
        embeddings=embeddings,
        embedding_model=embedding_model_name,
    )
    return file_id, len(chunks)


# ── Public MCP-style tool functions ───────────────────────────────────────────


async def github_list_repositories(
    token: str,
    per_page: int = 50,
) -> list[dict[str, Any]]:
    """List GitHub repositories accessible with the provided PAT."""
    return await fetch_repositories(token, per_page=per_page)


async def github_get_tree(
    token: str,
    owner: str,
    repo: str,
    branch: str = "main",
    path: str = "",
) -> list[dict[str, Any]]:
    """Return the browseable file tree for a path in a repository."""
    return await fetch_tree(token, owner, repo, branch, path)


async def github_get_file(
    token: str,
    owner: str,
    repo: str,
    branch: str = "main",
    path: str = "",
) -> dict[str, Any]:
    """Fetch a single file's content (no persistence)."""
    return await fetch_file(token, owner, repo, path, branch)


async def github_import_file(
    token: str,
    owner: str,
    repo: str,
    branch: str = "main",
    path: str = "",
    chat_id: str | None = None,
    user_id: str = "",
) -> dict[str, Any]:
    """
    Fetch a single file and save it through the full persistence pipeline.

    Returns all file metadata plus persistence results (file_id, chunk_count,
    source fields) so the route can build a complete ImportFileResponse.
    """
    data = await fetch_file(token, owner, repo, path, branch)
    file_id, chunk_count = await _persist_file(data, owner, repo, branch, path, chat_id, user_id)
    return {
        **data,
        "file_id": file_id,
        "chunk_count": chunk_count,
        "source": "github",
        "owner": owner,
        "repo": repo,
        "branch": branch,
        "path": path,
    }


async def github_import_folder(
    token: str,
    owner: str,
    repo: str,
    branch: str = "main",
    path: str = "",
    chat_id: str | None = None,
    user_id: str = "",
    max_files: int = 25,
) -> GitHubImportResult:
    """
    Recursively import all supported files under a folder path.

    Skips IGNORED_FOLDERS, unsupported extensions, and files over 1 MB.
    Stops importing once max_files is reached.
    """
    to_import, skipped = await _collect_importable_files(
        token, owner, repo, branch, path, max_files
    )

    imported_files: list[GitHubImportedFile] = []

    for file_info in to_import:
        file_path: str = file_info["path"]
        file_name: str = file_info["name"]
        try:
            data = await fetch_file(token, owner, repo, file_path, branch)
            file_id, chunk_count = await _persist_file(
                data, owner, repo, branch, file_path, chat_id, user_id
            )
            imported_files.append({
                "file_id": file_id,
                "filename": file_name,
                "path": file_path,
                "chunk_count": chunk_count,
            })
        except ValueError as exc:
            msg = str(exc).lower()
            if "binary" in msg or "utf-8" in msg or "decoded" in msg:
                skipped.append({"path": file_path, "reason": "binary"})
            elif "too large" in msg:
                skipped.append({"path": file_path, "reason": "too_large"})
            else:
                skipped.append({"path": file_path, "reason": "unsupported_type"})
        except Exception as exc:
            logger.warning("Unexpected error importing %s/%s/%s: %s", owner, repo, file_path, exc)
            skipped.append({"path": file_path, "reason": "binary"})

    return {
        "imported_count": len(imported_files),
        "skipped_count": len(skipped),
        "files": imported_files,
        "skipped": skipped,
    }


async def github_index_repository(
    token: str,
    owner: str,
    repo: str,
    branch: str = "main",
    chat_id: str | None = None,
    user_id: str = "",
    max_files: int = 50,
) -> GitHubImportResult:
    """
    Index an entire repository starting from the root.

    Behaves like github_import_folder with path="" but uses the higher
    default limit (50 files instead of 25).
    """
    return await github_import_folder(
        token=token,
        owner=owner,
        repo=repo,
        branch=branch,
        path="",
        chat_id=chat_id,
        user_id=user_id,
        max_files=max_files,
    )


# ── MCP tool dispatcher ────────────────────────────────────────────────────────

_KNOWN_TOOLS: frozenset[str] = frozenset({
    "github_list_repositories",
    "github_get_tree",
    "github_import_file",
    "github_import_folder",
    "github_index_repository",
})


async def dispatch_mcp_tool(
    tool_name: str,
    token: str,
    args: dict[str, Any],
    user_id: str = "",
) -> GitHubMCPToolResult:
    """
    Route a named MCP tool call to the correct function.

    The token is accepted as a separate parameter and is NEVER included in the
    returned GitHubMCPToolResult — it is used only for the GitHub API call.
    """
    if tool_name not in _KNOWN_TOOLS:
        return {
            "tool_name": tool_name,
            "success": False,
            "data": None,
            "error": f"Unknown tool: '{tool_name}'. Known tools: {sorted(_KNOWN_TOOLS)}",
        }

    try:
        if tool_name == "github_list_repositories":
            data = await github_list_repositories(token, per_page=args.get("per_page", 50))

        elif tool_name == "github_get_tree":
            data = await github_get_tree(
                token,
                owner=args["owner"],
                repo=args["repo"],
                branch=args.get("branch", "main"),
                path=args.get("path", ""),
            )

        elif tool_name == "github_import_file":
            data = await github_import_file(
                token,
                owner=args["owner"],
                repo=args["repo"],
                branch=args.get("branch", "main"),
                path=args["path"],
                chat_id=args.get("chat_id"),
                user_id=user_id,
            )
            # strip raw content from MCP response to keep payload small
            data = {k: v for k, v in data.items() if k != "content"}

        elif tool_name == "github_import_folder":
            data = await github_import_folder(
                token,
                owner=args["owner"],
                repo=args["repo"],
                branch=args.get("branch", "main"),
                path=args.get("path", ""),
                chat_id=args.get("chat_id"),
                user_id=user_id,
                max_files=args.get("max_files", 25),
            )

        elif tool_name == "github_index_repository":
            data = await github_index_repository(
                token,
                owner=args["owner"],
                repo=args["repo"],
                branch=args.get("branch", "main"),
                chat_id=args.get("chat_id"),
                user_id=user_id,
                max_files=args.get("max_files", 50),
            )

        return {"tool_name": tool_name, "success": True, "data": data, "error": None}

    except KeyError as exc:
        return {
            "tool_name": tool_name,
            "success": False,
            "data": None,
            "error": f"Missing required argument: {exc}",
        }
    except ValueError as exc:
        return {"tool_name": tool_name, "success": False, "data": None, "error": str(exc)}
    except Exception as exc:
        logger.warning("MCP tool %s failed: %s", tool_name, exc)
        return {
            "tool_name": tool_name,
            "success": False,
            "data": None,
            "error": "Internal error — check server logs.",
        }
