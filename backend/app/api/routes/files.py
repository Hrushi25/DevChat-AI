import logging

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.schemas.files import FileChunkItem, FileChunksResponse, FileUploadResponse
from app.services.database.file_chunk_repository import get_chunks_for_file, save_file_chunks
from app.services.database.file_repository import save_uploaded_file
from app.services.database.supabase_client import is_persistence_enabled
from app.services.files.file_processor import process_upload
from app.services.limits.rate_limiter import check_file_upload_limit, record_file_upload
from app.services.rag.chunker import chunk_text

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.post("/files/upload", response_model=FileUploadResponse)
async def upload_file(file: UploadFile = File(...)) -> FileUploadResponse:
    upload_check = await check_file_upload_limit(settings.DEV_USER_ID)
    if not upload_check["allowed"]:
        raise HTTPException(
            status_code=429,
            detail={
                "error": "rate_limit_exceeded",
                "limit_type": upload_check.get("limit_type", "daily_file_uploads"),
                "message": upload_check.get("message", "Daily file upload limit exceeded"),
            },
        )
    await record_file_upload(settings.DEV_USER_ID)

    data = await process_upload(file)

    file_id: str | None = None
    chunk_count = 0

    if is_persistence_enabled():
        saved = await save_uploaded_file(
            user_id=settings.DEV_USER_ID,
            filename=data["filename"],
            content_type=data["content_type"],
            size_bytes=data["size_bytes"],
            line_count=data["line_count"],
            char_count=data["char_count"],
            content=data["content"],
            preview=data["preview"],
        )
        file_id = saved["id"]

        chunks = chunk_text(data["content"])
        if chunks:
            embeddings: list[list[float]] | None = None
            embedding_model_name: str | None = None

            if settings.ENABLE_VECTOR_RAG:
                try:
                    from app.services.rag.embeddings import generate_embedding

                    embeddings = [generate_embedding(chunk) for chunk in chunks]
                    embedding_model_name = settings.GEMINI_EMBEDDING_MODEL
                except Exception as exc:
                    logger.warning(
                        "Embedding generation failed — saving chunks without embeddings: %s", exc
                    )

            await save_file_chunks(
                file_id=file_id,
                user_id=settings.DEV_USER_ID,
                chat_id=None,
                chunks=chunks,
                embeddings=embeddings,
                embedding_model=embedding_model_name,
            )
            chunk_count = len(chunks)

    return FileUploadResponse(file_id=file_id, chunk_count=chunk_count, **data)


@router.delete("/files/{file_id}")
async def delete_file_endpoint(file_id: str) -> dict[str, bool]:
    if not is_persistence_enabled():
        return {"deleted": True}
    from app.services.database.file_repository import delete_file

    deleted = await delete_file(file_id, settings.DEV_USER_ID)
    if not deleted:
        raise HTTPException(status_code=404, detail="File not found")
    return {"deleted": True}


@router.get("/files/{file_id}/chunks", response_model=FileChunksResponse)
async def get_file_chunks(file_id: str) -> FileChunksResponse:
    if not is_persistence_enabled():
        return FileChunksResponse(file_id=file_id, chunks=[])

    rows = await get_chunks_for_file(file_id, settings.DEV_USER_ID)
    if not rows:
        raise HTTPException(status_code=404, detail="No chunks found for this file.")

    chunks = [
        FileChunkItem(
            id=row["id"],
            chunk_index=row["chunk_index"],
            char_count=row["char_count"],
            token_estimate=row["token_estimate"],
            preview=row["content"][:300],
            has_embedding=row.get("embedding_model") is not None,
            embedding_model=row.get("embedding_model"),
        )
        for row in rows
    ]
    return FileChunksResponse(file_id=file_id, chunks=chunks)
