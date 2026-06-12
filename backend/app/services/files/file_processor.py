import pathlib

from fastapi import HTTPException, UploadFile

ALLOWED_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".json", ".csv", ".yaml", ".yml",
}
MAX_SIZE_BYTES = 1 * 1024 * 1024  # 1 MB
PREVIEW_CHARS = 1000


async def process_upload(file: UploadFile) -> dict[str, object]:
    ext = pathlib.Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{ext}'. Allowed: {allowed}",
        )

    raw = await file.read()

    if len(raw) > MAX_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum allowed size is 1 MB ({MAX_SIZE_BYTES} bytes).",
        )

    if len(raw) == 0:
        raise HTTPException(status_code=422, detail="File is empty.")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=422, detail="File could not be decoded as UTF-8.")

    return {
        "filename": file.filename or "",
        "content_type": file.content_type or "application/octet-stream",
        "size_bytes": len(raw),
        "line_count": len(text.splitlines()),
        "char_count": len(text),
        "preview": text[:PREVIEW_CHARS],
        "content": text,
    }
