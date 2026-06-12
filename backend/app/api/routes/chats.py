from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.schemas.chat import RenameChatRequest
from app.schemas.files import ChatFileItem, ChatFilesResponse
from app.services.database.chat_repository import (
    delete_chat,
    get_messages,
    list_chats,
    rename_chat,
)
from app.services.database.file_repository import list_uploaded_files_for_chat
from app.services.database.supabase_client import is_persistence_enabled

router = APIRouter(prefix="/api")


@router.get("/chats")
async def list_user_chats() -> dict[str, list]:
    if not is_persistence_enabled():
        return {"chats": []}
    chats = await list_chats(settings.DEV_USER_ID)
    return {"chats": chats}


@router.get("/chats/{chat_id}/messages")
async def get_chat_messages(chat_id: str) -> dict[str, object]:
    if not is_persistence_enabled():
        return {"chat_id": chat_id, "messages": []}
    msgs = await get_messages(chat_id)
    return {"chat_id": chat_id, "messages": msgs}


@router.get("/chats/{chat_id}/files", response_model=ChatFilesResponse)
async def get_chat_files(chat_id: str) -> ChatFilesResponse:
    if not is_persistence_enabled():
        return ChatFilesResponse(chat_id=chat_id, files=[])
    rows = await list_uploaded_files_for_chat(chat_id, settings.DEV_USER_ID)
    files = [ChatFileItem(**row) for row in rows]
    return ChatFilesResponse(chat_id=chat_id, files=files)


@router.patch("/chats/{chat_id}")
async def rename_chat_endpoint(chat_id: str, req: RenameChatRequest) -> dict[str, object]:
    if not is_persistence_enabled():
        return {"id": chat_id, "title": req.title}
    row = await rename_chat(chat_id, settings.DEV_USER_ID, req.title)
    if row is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    return row


@router.delete("/chats/{chat_id}")
async def delete_chat_endpoint(chat_id: str) -> dict[str, bool]:
    if not is_persistence_enabled():
        return {"deleted": True}
    deleted = await delete_chat(chat_id, settings.DEV_USER_ID)
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat not found")
    return {"deleted": True}
