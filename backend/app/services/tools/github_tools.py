from app.services.database.file_repository import (
    get_uploaded_file,
    list_github_files_for_chat,
)
from app.services.database.supabase_client import is_persistence_enabled
from app.services.tools.base import ToolResult, make_error


async def get_github_file_metadata_tool(user_id: str, file_id: str) -> ToolResult:
    """Return GitHub source metadata for a file imported from a repository."""
    if not is_persistence_enabled():
        return make_error("get_github_file_metadata_tool", "Persistence is not enabled.")
    if not file_id:
        return make_error("get_github_file_metadata_tool", "No file_id provided.")

    record = await get_uploaded_file(file_id, user_id)
    if not record:
        return make_error("get_github_file_metadata_tool", f"File {file_id} not found.")

    if record.get("source") != "github":
        return make_error(
            "get_github_file_metadata_tool",
            f"File {file_id} was not imported from GitHub (source: {record.get('source')}).",
        )

    owner = record.get("source_owner") or ""
    repo = record.get("source_repo") or ""
    path = record.get("source_path") or ""
    return {
        "tool_name": "get_github_file_metadata_tool",
        "success": True,
        "content": f"GitHub file: {owner}/{repo}/{path}",
        "metadata": {
            "filename": record["filename"],
            "owner": owner,
            "repo": repo,
            "branch": record.get("source_branch"),
            "path": path,
            "source_url": record.get("source_url"),
        },
        "error": None,
    }


# Alias used by tool_router to match the spec name.
get_github_imported_file_metadata_tool = get_github_file_metadata_tool


async def list_github_files_for_chat_tool(user_id: str, chat_id: str) -> ToolResult:
    """
    Return a summary of GitHub-imported files in a chat session.

    Metadata includes repo_names so execute_tools can build github_context.
    Does NOT require a GitHub PAT — queries persisted records only.
    """
    if not is_persistence_enabled():
        return make_error("list_github_files_for_chat_tool", "Persistence is not enabled.")
    if not chat_id:
        return make_error("list_github_files_for_chat_tool", "No chat_id provided.")

    files = await list_github_files_for_chat(chat_id, user_id)
    repo_names = sorted({
        f"{f['source_owner']}/{f['source_repo']}"
        for f in files
        if f.get("source_owner") and f.get("source_repo")
    })
    file_summaries = [
        {
            "id": f["id"],
            "filename": f["filename"],
            "path": f.get("source_path"),
            "repo": f"{f.get('source_owner')}/{f.get('source_repo')}",
        }
        for f in files
    ]
    names_str = ", ".join(f["filename"] for f in files) if files else "none"
    return {
        "tool_name": "list_github_files_for_chat_tool",
        "success": True,
        "content": f"GitHub files in chat: {names_str}",
        "metadata": {
            "files": file_summaries,
            "file_count": len(files),
            "repo_names": repo_names,
        },
        "error": None,
    }


async def github_repo_summary_tool(user_id: str, chat_id: str) -> ToolResult:
    """
    Return a human-readable summary of GitHub repos imported into a chat.

    Thin wrapper around list_github_files_for_chat_tool that produces a
    prose summary string suitable for injection into the LLM context.
    """
    result = await list_github_files_for_chat_tool(user_id, chat_id)
    if not result["success"]:
        return result

    meta = result["metadata"]
    file_count: int = meta["file_count"]
    repo_names: list[str] = meta["repo_names"]

    if file_count == 0:
        summary = "No GitHub files have been imported into this chat session."
    else:
        repos_str = ", ".join(repo_names) if repo_names else "unknown repo"
        summary = (
            f"{file_count} file{'s' if file_count != 1 else ''} from "
            f"{repos_str} {'are' if file_count != 1 else 'is'} available as context."
        )

    return {
        "tool_name": "github_repo_summary_tool",
        "success": True,
        "content": summary,
        "metadata": meta,
        "error": None,
    }


async def retrieve_github_repo_context_tool(
    user_id: str,
    query: str,
    chat_id: str,
    top_k: int = 4,
) -> ToolResult:
    """
    Retrieve relevant chunks from GitHub-imported files in a chat session.

    Unlike retrieve_context_tool (which searches all chat files), this tool
    restricts retrieval to files where source='github'. Does NOT require a
    GitHub PAT — queries persisted chunks only.
    """
    from app.core.config import settings
    from app.services.database.file_chunk_repository import get_chunks_for_file
    from app.services.rag.context_builder import build_rag_context
    from app.services.rag.keyword_retriever import retrieve_relevant_chunks

    if not is_persistence_enabled():
        return make_error("retrieve_github_repo_context_tool", "Persistence is not enabled.")
    if not chat_id:
        return make_error("retrieve_github_repo_context_tool", "No chat_id provided.")

    github_files = await list_github_files_for_chat(chat_id, user_id)
    if not github_files:
        return make_error(
            "retrieve_github_repo_context_tool",
            "No GitHub-imported files found in this chat.",
        )

    # Gather chunks from all GitHub files in the chat.
    all_chunks: list[dict] = []
    for f in github_files:
        file_chunks = await get_chunks_for_file(f["id"], user_id)
        # Tag each chunk with its file_id so sources can be attributed.
        for chunk in file_chunks:
            chunk.setdefault("file_id", f["id"])
        all_chunks.extend(file_chunks)

    if not all_chunks:
        return make_error(
            "retrieve_github_repo_context_tool", "No chunks found for GitHub files."
        )

    # Vector or keyword retrieval.
    if settings.ENABLE_VECTOR_RAG:
        try:
            from app.services.rag.vector_retriever import retrieve_semantic_chunks

            relevant, mode = await retrieve_semantic_chunks(
                user_id=user_id,
                query=query,
                chunks=all_chunks,
                chat_id=chat_id,
                top_k=top_k,
                similarity_threshold=settings.RAG_SIMILARITY_THRESHOLD,
            )
        except Exception:
            relevant = retrieve_relevant_chunks(query, all_chunks, top_k=top_k)
            mode = "keyword"
    else:
        relevant = retrieve_relevant_chunks(query, all_chunks, top_k=top_k)
        mode = "keyword"

    if not relevant:
        return make_error("retrieve_github_repo_context_tool", "No relevant chunks found.")

    repo_names = sorted({
        f"{f.get('source_owner')}/{f.get('source_repo')}"
        for f in github_files
        if f.get("source_owner") and f.get("source_repo")
    })
    context = build_rag_context("GitHub repository", relevant)
    return {
        "tool_name": "retrieve_github_repo_context_tool",
        "success": True,
        "content": context,
        "metadata": {
            "mode": mode,
            "chunk_count": len(relevant),
            "repo_names": repo_names,
            "file_count": len(github_files),
        },
        "error": None,
    }
