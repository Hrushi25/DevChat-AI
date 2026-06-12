from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_repos_missing_token_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/github/repos", json={"token": ""})
    assert response.status_code == 422
    assert "token" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_repos_returns_repository_list() -> None:
    mock_repos = [
        {
            "owner": "alice",
            "name": "my-repo",
            "full_name": "alice/my-repo",
            "default_branch": "main",
            "private": False,
            "html_url": "https://github.com/alice/my-repo",
        }
    ]
    with patch(
        "app.api.routes.github.fetch_repositories",
        new_callable=AsyncMock,
        return_value=mock_repos,
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/github/repos", json={"token": "ghp_test123"})
    assert response.status_code == 200
    data = response.json()
    assert data["repositories"][0]["owner"] == "alice"
    assert data["repositories"][0]["name"] == "my-repo"


@pytest.mark.asyncio
async def test_repos_invalid_token_returns_401() -> None:
    with patch(
        "app.api.routes.github.fetch_repositories",
        new_callable=AsyncMock,
        side_effect=ValueError("Invalid or expired GitHub token."),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/github/repos", json={"token": "bad_token"})
    assert response.status_code == 401
    assert "token" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_tree_missing_owner_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/github/tree",
            json={"token": "ghp_test", "owner": "", "repo": "", "branch": "main", "path": ""},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_tree_returns_sorted_items() -> None:
    mock_items = [
        {"name": "src", "path": "src", "type": "dir", "size": 0, "supported": False},
        {"name": "README.md", "path": "README.md", "type": "file", "size": 100, "supported": True},
    ]
    with patch(
        "app.api.routes.github.fetch_tree",
        new_callable=AsyncMock,
        return_value=mock_items,
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/github/tree",
                json={
                    "token": "ghp_test",
                    "owner": "alice",
                    "repo": "my-repo",
                    "branch": "main",
                    "path": "",
                },
            )
    assert response.status_code == 200
    data = response.json()
    assert data["owner"] == "alice"
    assert data["repo"] == "my-repo"
    assert len(data["items"]) == 2
    file_item = next(i for i in data["items"] if i["type"] == "file")
    assert file_item["supported"] is True


@pytest.mark.asyncio
async def test_import_file_missing_token_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/github/import-file",
            json={"token": "", "owner": "alice", "repo": "my-repo", "path": "README.md"},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_import_file_missing_path_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/github/import-file",
            json={"token": "ghp_test", "owner": "alice", "repo": "my-repo", "path": ""},
        )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_import_file_without_persistence_returns_source_metadata() -> None:
    # The route now delegates to github_mcp.github_import_file — patch that.
    mock_result = {
        "filename": "README.md",
        "content_type": "text/plain",
        "size_bytes": 42,
        "line_count": 3,
        "char_count": 42,
        "preview": "# Hello\n",
        "content": "# Hello\nThis is a test file.\n",
        "file_id": None,
        "chunk_count": 0,
        "source": "github",
        "owner": "alice",
        "repo": "my-repo",
        "branch": "main",
        "path": "README.md",
    }
    with patch(
        "app.api.routes.github.github_import_file",
        new=AsyncMock(return_value=mock_result),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/github/import-file",
                json={
                    "token": "ghp_test",
                    "owner": "alice",
                    "repo": "my-repo",
                    "branch": "main",
                    "path": "README.md",
                },
            )
    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "github"
    assert data["owner"] == "alice"
    assert data["repo"] == "my-repo"
    assert data["branch"] == "main"
    assert data["path"] == "README.md"
    assert data["file_id"] is None
    assert data["chunk_count"] == 0


@pytest.mark.asyncio
async def test_import_file_source_fields_match_request() -> None:
    mock_result = {
        "filename": "app.py",
        "content_type": "text/plain",
        "size_bytes": 30,
        "line_count": 2,
        "char_count": 30,
        "preview": "def main(): pass",
        "content": "def main():\n    pass\n",
        "file_id": None,
        "chunk_count": 0,
        "source": "github",
        "owner": "bob",
        "repo": "cool-project",
        "branch": "develop",
        "path": "src/app.py",
    }
    with patch(
        "app.api.routes.github.github_import_file",
        new=AsyncMock(return_value=mock_result),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/github/import-file",
                json={
                    "token": "ghp_test",
                    "owner": "bob",
                    "repo": "cool-project",
                    "branch": "develop",
                    "path": "src/app.py",
                },
            )
    assert response.status_code == 200
    data = response.json()
    assert data["owner"] == "bob"
    assert data["repo"] == "cool-project"
    assert data["branch"] == "develop"
    assert data["path"] == "src/app.py"
    assert data["filename"] == "app.py"
