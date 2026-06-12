from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_upload_txt_file() -> None:
    content = b"Hello, world!\nThis is a test file."
    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/files/upload",
                files={"file": ("test.txt", content, "text/plain")},
            )
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "test.txt"
    assert body["size_bytes"] == len(content)
    assert body["line_count"] == 2
    assert body["char_count"] == len(content)
    assert "Hello" in body["preview"]


@pytest.mark.asyncio
async def test_upload_py_file() -> None:
    content = b'def hello():\n    return "world"\n'
    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                "/api/files/upload",
                files={"file": ("main.py", content, "text/x-python")},
            )
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "main.py"
    assert body["line_count"] == 2
    assert "def hello" in body["preview"]


@pytest.mark.asyncio
async def test_upload_unsupported_extension_returns_415() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/files/upload",
            files={"file": ("image.png", b"fake image bytes", "image/png")},
        )
    assert response.status_code == 415
    assert "Unsupported" in response.json()["detail"]


@pytest.mark.asyncio
async def test_upload_oversized_file_returns_413() -> None:
    content = b"x" * (1024 * 1024 + 1)  # 1 MB + 1 byte
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/files/upload",
            files={"file": ("big.txt", content, "text/plain")},
        )
    assert response.status_code == 413
    assert "too large" in response.json()["detail"]


@pytest.mark.asyncio
async def test_upload_empty_file_returns_422() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/api/files/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        )
    assert response.status_code == 422
    assert "empty" in response.json()["detail"].lower()


# ── DELETE /api/files/{file_id} ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_delete_file_without_persistence_returns_deleted() -> None:
    from unittest.mock import patch

    with patch("app.api.routes.files.is_persistence_enabled", return_value=False):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/files/file-abc")
    assert response.status_code == 200
    assert response.json() == {"deleted": True}


@pytest.mark.asyncio
async def test_delete_file_with_persistence_calls_repository() -> None:
    from unittest.mock import AsyncMock, patch

    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.services.database.file_repository.delete_file",
            new=AsyncMock(return_value=True),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/files/file-abc")
    assert response.status_code == 200
    assert response.json()["deleted"] is True


@pytest.mark.asyncio
async def test_delete_file_not_found_returns_404() -> None:
    from unittest.mock import AsyncMock, patch

    with (
        patch("app.api.routes.files.is_persistence_enabled", return_value=True),
        patch(
            "app.services.database.file_repository.delete_file",
            new=AsyncMock(return_value=False),
        ),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.delete("/api/files/nonexistent")
    assert response.status_code == 404
