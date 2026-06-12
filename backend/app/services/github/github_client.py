import base64
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
MAX_FILE_SIZE = 1 * 1024 * 1024  # 1 MB


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


async def list_repositories(token: str, per_page: int = 50) -> list[dict[str, Any]]:
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{GITHUB_API_BASE}/user/repos",
            headers=_headers(token),
            params={"per_page": per_page, "sort": "updated"},
        )
    if response.status_code == 401:
        raise ValueError("Invalid or expired GitHub token.")
    response.raise_for_status()
    return response.json()


async def get_repository_tree(
    token: str, owner: str, repo: str, branch: str = "main", path: str = ""
) -> list[dict[str, Any]]:
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents"
    if path:
        url = f"{url}/{path}"
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=_headers(token), params={"ref": branch})
    if response.status_code == 401:
        raise ValueError("Invalid or expired GitHub token.")
    if response.status_code == 404:
        raise ValueError(f"Path '{path}' not found in {owner}/{repo}@{branch}.")
    response.raise_for_status()
    data = response.json()
    # GitHub returns a list for directories, a single dict for files
    if isinstance(data, dict):
        return [data]
    return data


async def get_file_content(
    token: str, owner: str, repo: str, path: str, branch: str = "main"
) -> tuple[str, int]:
    """Fetch file content from GitHub and return (decoded_text, size_bytes).

    Raises ValueError for auth failures, missing files, binary files, or oversized files.
    The token is never logged.
    """
    url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/contents/{path}"
    async with httpx.AsyncClient() as client:
        response = await client.get(url, headers=_headers(token), params={"ref": branch})
    if response.status_code == 401:
        raise ValueError("Invalid or expired GitHub token.")
    if response.status_code == 404:
        raise ValueError(f"File '{path}' not found in {owner}/{repo}@{branch}.")
    response.raise_for_status()
    data = response.json()

    if data.get("type") != "file":
        raise ValueError(f"'{path}' is not a file.")

    size = data.get("size", 0)
    if size > MAX_FILE_SIZE:
        raise ValueError(f"File too large: {size} bytes (max 1 MB).")

    if data.get("encoding") != "base64" or not data.get("content"):
        raise ValueError(
            f"Cannot retrieve content for '{path}' — it may be too large for the GitHub API."
        )

    raw = base64.b64decode(data["content"].replace("\n", ""))
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(
            f"File '{path}' could not be decoded as UTF-8 — it may be a binary file."
        )

    return text, size
