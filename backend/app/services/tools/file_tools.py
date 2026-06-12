from app.services.database.file_repository import get_uploaded_file, list_uploaded_files_for_chat
from app.services.database.supabase_client import is_persistence_enabled
from app.services.tools.base import ToolResult, make_error


async def list_chat_files_tool(user_id: str, chat_id: str) -> ToolResult:
    """Return a summary of files attached to a chat session."""
    if not is_persistence_enabled():
        return make_error("list_chat_files_tool", "Persistence is not enabled.")
    if not chat_id:
        return make_error("list_chat_files_tool", "No chat_id provided.")

    files = await list_uploaded_files_for_chat(chat_id, user_id)
    summaries = [
        {
            "id": f["id"],
            "filename": f["filename"],
            "size_bytes": f["size_bytes"],
            "line_count": f["line_count"],
        }
        for f in files
    ]
    names = ", ".join(s["filename"] for s in summaries) if summaries else "none"
    return {
        "tool_name": "list_chat_files_tool",
        "success": True,
        "content": f"Files in chat: {names}",
        "metadata": {"files": summaries, "count": len(summaries)},
        "error": None,
    }


async def get_file_metadata_tool(user_id: str, file_id: str) -> ToolResult:
    """Return safe metadata for an uploaded file (no content)."""
    if not is_persistence_enabled():
        return make_error("get_file_metadata_tool", "Persistence is not enabled.")
    if not file_id:
        return make_error("get_file_metadata_tool", "No file_id provided.")

    record = await get_uploaded_file(file_id, user_id)
    if not record:
        return make_error("get_file_metadata_tool", f"File {file_id} not found.")

    return {
        "tool_name": "get_file_metadata_tool",
        "success": True,
        "content": (
            f"File: {record['filename']} "
            f"({record['size_bytes']} bytes, {record['line_count']} lines)"
        ),
        "metadata": {
            "id": record["id"],
            "filename": record["filename"],
            "size_bytes": record["size_bytes"],
            "line_count": record["line_count"],
            "char_count": record["char_count"],
        },
        "error": None,
    }
