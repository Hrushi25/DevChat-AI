"""
Tests for the GitHub MCP service layer and its API routes.
All GitHub REST API calls are mocked — no real token required.
"""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


# ── MCP tool dispatch route ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_mcp_tool_unknown_name_returns_400() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/github/mcp/tool",
            json={"tool_name": "nonexistent_tool", "token": "ghp_fake", "args": {}},
        )
    assert res.status_code == 400
    assert "Unknown tool" in res.json()["detail"]


@pytest.mark.asyncio
async def test_mcp_tool_response_does_not_contain_token() -> None:
    mock_repos = [
        {
            "owner": "alice",
            "name": "myrepo",
            "full_name": "alice/myrepo",
            "default_branch": "main",
            "private": False,
            "html_url": "https://github.com/alice/myrepo",
        }
    ]
    with patch(
        "app.services.mcp.github_mcp.fetch_repositories",
        new=AsyncMock(return_value=mock_repos),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/mcp/tool",
                json={
                    "tool_name": "github_list_repositories",
                    "token": "ghp_super_secret",
                    "args": {},
                },
            )
    assert res.status_code == 200
    body = res.text
    assert "ghp_super_secret" not in body


@pytest.mark.asyncio
async def test_mcp_tool_list_repos_returns_data() -> None:
    mock_repos = [
        {
            "owner": "bob",
            "name": "project",
            "full_name": "bob/project",
            "default_branch": "main",
            "private": False,
            "html_url": "https://github.com/bob/project",
        }
    ]
    with patch(
        "app.services.mcp.github_mcp.fetch_repositories",
        new=AsyncMock(return_value=mock_repos),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/mcp/tool",
                json={"tool_name": "github_list_repositories", "token": "ghp_fake", "args": {}},
            )
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["tool_name"] == "github_list_repositories"
    assert data["error"] is None


@pytest.mark.asyncio
async def test_mcp_tool_missing_required_arg_returns_error() -> None:
    """github_get_tree requires owner and repo in args."""
    with patch(
        "app.services.mcp.github_mcp.github_get_tree",
        new=AsyncMock(return_value=[]),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/mcp/tool",
                json={
                    "tool_name": "github_get_tree",
                    "token": "ghp_fake",
                    "args": {},  # missing owner, repo
                },
            )
    assert res.status_code == 200  # dispatch returns success=False, not HTTP error
    data = res.json()
    assert data["success"] is False
    assert data["error"] is not None


# ── Folder import service layer ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_folder_import_skips_ignored_folders() -> None:
    """node_modules directory is added to skipped list, not walked."""
    from app.services.mcp.github_mcp import _collect_importable_files

    tree_root = [
        {"name": "src", "path": "src", "type": "dir", "size": 0},
        {"name": "node_modules", "path": "node_modules", "type": "dir", "size": 0},
        {"name": "README.md", "path": "README.md", "type": "file", "size": 100},
    ]
    tree_src = [
        {"name": "main.py", "path": "src/main.py", "type": "file", "size": 200},
    ]

    call_map = {
        "": tree_root,
        "src": tree_src,
    }

    async def mock_tree(token, owner, repo, branch, path):
        return call_map.get(path, [])

    with patch("app.services.mcp.github_mcp.get_repository_tree", side_effect=mock_tree):
        to_import, skipped = await _collect_importable_files(
            "ghp_fake", "owner", "repo", "main", "", max_files=25
        )

    skipped_paths = [s["path"] for s in skipped]
    assert "node_modules" in skipped_paths
    skipped_reasons = {s["path"]: s["reason"] for s in skipped}
    assert skipped_reasons["node_modules"] == "ignored_folder"

    imported_paths = [f["path"] for f in to_import]
    assert "src/main.py" in imported_paths
    assert "README.md" in imported_paths


@pytest.mark.asyncio
async def test_folder_import_skips_unsupported_extension() -> None:
    from app.services.mcp.github_mcp import _collect_importable_files

    tree = [
        {"name": "app.py", "path": "app.py", "type": "file", "size": 100},
        {"name": "image.png", "path": "image.png", "type": "file", "size": 500},
        {"name": "data.csv", "path": "data.csv", "type": "file", "size": 200},
    ]

    with patch("app.services.mcp.github_mcp.get_repository_tree", new=AsyncMock(return_value=tree)):
        to_import, skipped = await _collect_importable_files(
            "ghp_fake", "o", "r", "main", "", max_files=25
        )

    imported_paths = [f["path"] for f in to_import]
    assert "app.py" in imported_paths
    assert "data.csv" in imported_paths
    assert "image.png" not in imported_paths

    skipped_paths = [s["path"] for s in skipped]
    assert "image.png" in skipped_paths


@pytest.mark.asyncio
async def test_folder_import_respects_max_files() -> None:
    from app.services.mcp.github_mcp import _collect_importable_files

    # 10 Python files — max_files=3 means only 3 are collected
    tree = [
        {"name": f"file{i}.py", "path": f"file{i}.py", "type": "file", "size": 100}
        for i in range(10)
    ]

    with patch("app.services.mcp.github_mcp.get_repository_tree", new=AsyncMock(return_value=tree)):
        to_import, _ = await _collect_importable_files(
            "ghp_fake", "o", "r", "main", "", max_files=3
        )

    assert len(to_import) == 3


@pytest.mark.asyncio
async def test_repo_index_respects_max_files() -> None:
    from app.services.mcp.github_mcp import github_index_repository

    tree = [
        {"name": f"f{i}.py", "path": f"f{i}.py", "type": "file", "size": 50}
        for i in range(20)
    ]

    with (
        patch("app.services.mcp.github_mcp.get_repository_tree", new=AsyncMock(return_value=tree)),
        patch(
            "app.services.mcp.github_mcp.fetch_file",
            new=AsyncMock(return_value={
                "filename": "x.py",
                "content_type": "text/plain",
                "size_bytes": 50,
                "line_count": 2,
                "char_count": 20,
                "preview": "x = 1",
                "content": "x = 1\n",
            }),
        ),
        patch("app.services.mcp.github_mcp.is_persistence_enabled", return_value=False),
    ):
        result = await github_index_repository(
            "ghp_fake", "owner", "repo", "main",
            chat_id=None, user_id="dev", max_files=5
        )

    assert result["imported_count"] == 5
    assert result["imported_count"] + result["skipped_count"] <= 20


# ── Import summary shape ───────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_import_folder_summary_has_required_fields() -> None:
    from app.services.mcp.github_mcp import github_import_folder

    tree = [
        {"name": "util.py", "path": "src/util.py", "type": "file", "size": 100},
        {"name": "logo.png", "path": "src/logo.png", "type": "file", "size": 2000},
    ]

    with (
        patch("app.services.mcp.github_mcp.get_repository_tree", new=AsyncMock(return_value=tree)),
        patch(
            "app.services.mcp.github_mcp.fetch_file",
            new=AsyncMock(return_value={
                "filename": "util.py",
                "content_type": "text/plain",
                "size_bytes": 100,
                "line_count": 5,
                "char_count": 80,
                "preview": "def util(): ...",
                "content": "def util(): pass\n",
            }),
        ),
        patch("app.services.mcp.github_mcp.is_persistence_enabled", return_value=False),
    ):
        result = await github_import_folder(
            "ghp_fake", "o", "r", "main", "src",
            chat_id=None, user_id="dev"
        )

    assert "imported_count" in result
    assert "skipped_count" in result
    assert "files" in result
    assert "skipped" in result
    assert result["imported_count"] == 1
    assert result["skipped_count"] == 1
    assert result["skipped"][0]["reason"] == "unsupported_type"


# ── import-folder and index-repo routes ───────────────────────────────────────


@pytest.mark.asyncio
async def test_import_folder_route_missing_token_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/github/import-folder",
            json={"token": "", "owner": "o", "repo": "r"},
        )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_index_repo_route_missing_token_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/api/github/index-repo",
            json={"token": "", "owner": "o", "repo": "r"},
        )
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_import_folder_route_returns_summary() -> None:
    mock_result = {
        "imported_count": 2,
        "skipped_count": 0,
        "files": [
            {"file_id": None, "filename": "a.py", "path": "src/a.py", "chunk_count": 0},
            {"file_id": None, "filename": "b.py", "path": "src/b.py", "chunk_count": 0},
        ],
        "skipped": [],
    }
    with patch(
        "app.api.routes.github.github_import_folder",
        new=AsyncMock(return_value=mock_result),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/import-folder",
                json={"token": "ghp_fake", "owner": "o", "repo": "r", "branch": "main", "path": "src"},
            )
    assert res.status_code == 200
    data = res.json()
    assert data["imported_count"] == 2
    assert data["skipped_count"] == 0


@pytest.mark.asyncio
async def test_index_repo_route_returns_summary() -> None:
    mock_result = {
        "imported_count": 10,
        "skipped_count": 3,
        "files": [{"file_id": None, "filename": f"f{i}.py", "path": f"f{i}.py", "chunk_count": 0} for i in range(10)],
        "skipped": [{"path": f"img{i}.png", "reason": "unsupported_type"} for i in range(3)],
    }
    with patch(
        "app.api.routes.github.github_index_repository",
        new=AsyncMock(return_value=mock_result),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post(
                "/api/github/index-repo",
                json={"token": "ghp_fake", "owner": "o", "repo": "r"},
            )
    assert res.status_code == 200
    data = res.json()
    assert data["imported_count"] == 10
    assert data["skipped_count"] == 3
