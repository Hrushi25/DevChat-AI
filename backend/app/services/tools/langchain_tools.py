"""
LangChain tool definitions that wrap existing internal tools.

Each tool is a StructuredTool with:
- A clear name and description the model uses to decide when to call it
- A typed Pydantic input schema
- Safe outputs: no secrets, no raw embeddings, no full file content
- Never raises — returns an error string on failure

Tools are built as closures that bind the request context (user_id, file_id,
chat_id, rag_top_k) at call time via build_langchain_tools(). This lets the
same tool definitions serve every request without any global state.
"""
from __future__ import annotations

import logging

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_ALLOWED_TOOL_NAMES: frozenset[str] = frozenset({
    "retrieve_context",
    "list_chat_files",
    "get_file_metadata",
    "list_github_files_for_chat",
    "retrieve_github_repo_context",
})


# ── Input schemas ──────────────────────────────────────────────────────────────


class _RetrieveContextArgs(BaseModel):
    query: str = Field(
        description="Search query to find relevant chunks from uploaded documents or code files."
    )


class _NoArgs(BaseModel):
    """Placeholder schema for tools that take no arguments."""


class _GetFileMetadataArgs(BaseModel):
    file_id: str = Field(description="Unique ID of the uploaded file to inspect.")


class _RetrieveGithubArgs(BaseModel):
    query: str = Field(
        description="Search query to find relevant code from GitHub-imported repositories."
    )


# ── Factory ────────────────────────────────────────────────────────────────────


def build_langchain_tools(
    user_id: str,
    file_id: str | None = None,
    chat_id: str | None = None,
    rag_top_k: int = 4,
) -> list[StructuredTool]:
    """
    Return LangChain StructuredTool instances bound to the current request context.

    All five tools are returned; the model decides which (if any) to call.
    Tools that cannot run without a chat_id or file_id return a safe error
    string instead of raising an exception.
    """

    # ── retrieve_context ──────────────────────────────────────────────────────

    async def _retrieve_context(query: str) -> str:
        from app.services.tools.rag_tools import retrieve_context_tool

        try:
            result = await retrieve_context_tool(
                user_id=user_id,
                query=query,
                file_id=file_id,
                chat_id=chat_id,
                top_k=rag_top_k,
            )
            return result["content"] if result["success"] else f"No relevant context found: {result['error']}"
        except Exception as exc:
            logger.warning("retrieve_context tool error: %s", exc)
            return f"Tool error: {exc}"

    # ── list_chat_files ────────────────────────────────────────────────────────

    async def _list_chat_files(**_kwargs: object) -> str:
        if not chat_id:
            return "No active chat session — cannot list files."
        from app.services.tools.file_tools import list_chat_files_tool

        try:
            result = await list_chat_files_tool(user_id=user_id, chat_id=chat_id)
            return result["content"] if result["success"] else f"Could not list files: {result['error']}"
        except Exception as exc:
            logger.warning("list_chat_files tool error: %s", exc)
            return f"Tool error: {exc}"

    # ── get_file_metadata ──────────────────────────────────────────────────────

    async def _get_file_metadata(file_id: str) -> str:  # noqa: F811
        from app.services.tools.file_tools import get_file_metadata_tool

        try:
            result = await get_file_metadata_tool(user_id=user_id, file_id=file_id)
            return result["content"] if result["success"] else f"File not found: {result['error']}"
        except Exception as exc:
            logger.warning("get_file_metadata tool error: %s", exc)
            return f"Tool error: {exc}"

    # ── list_github_files_for_chat ─────────────────────────────────────────────

    async def _list_github_files(**_kwargs: object) -> str:
        if not chat_id:
            return "No active chat session — cannot list GitHub files."
        from app.services.tools.github_tools import list_github_files_for_chat_tool

        try:
            result = await list_github_files_for_chat_tool(user_id=user_id, chat_id=chat_id)
            return result["content"] if result["success"] else f"Could not list GitHub files: {result['error']}"
        except Exception as exc:
            logger.warning("list_github_files tool error: %s", exc)
            return f"Tool error: {exc}"

    # ── retrieve_github_repo_context ───────────────────────────────────────────

    async def _retrieve_github_context(query: str) -> str:
        if not chat_id:
            return "No active chat session — cannot retrieve GitHub context."
        from app.services.tools.github_tools import retrieve_github_repo_context_tool

        try:
            result = await retrieve_github_repo_context_tool(
                user_id=user_id,
                query=query,
                chat_id=chat_id,
                top_k=rag_top_k,
            )
            return result["content"] if result["success"] else f"No GitHub context found: {result['error']}"
        except Exception as exc:
            logger.warning("retrieve_github_repo_context tool error: %s", exc)
            return f"Tool error: {exc}"

    return [
        StructuredTool(
            name="retrieve_context",
            description=(
                "Retrieve relevant chunks from uploaded documents or code files for a query. "
                "Use this when the user asks about file contents, code definitions, or document data."
            ),
            args_schema=_RetrieveContextArgs,
            coroutine=_retrieve_context,
        ),
        StructuredTool(
            name="list_chat_files",
            description=(
                "List all files uploaded in the current chat session. "
                "Use this to discover what documents or code files are available before retrieving context."
            ),
            args_schema=_NoArgs,
            coroutine=_list_chat_files,
        ),
        StructuredTool(
            name="get_file_metadata",
            description=(
                "Get metadata (filename, size, line count) for a specific uploaded file by ID. "
                "Returns metadata only — does not return file content."
            ),
            args_schema=_GetFileMetadataArgs,
            coroutine=_get_file_metadata,
        ),
        StructuredTool(
            name="list_github_files_for_chat",
            description=(
                "List GitHub-imported files available in the current chat session. "
                "Use this to see which GitHub repositories and files have been indexed."
            ),
            args_schema=_NoArgs,
            coroutine=_list_github_files,
        ),
        StructuredTool(
            name="retrieve_github_repo_context",
            description=(
                "Retrieve relevant code from GitHub-imported repositories for a query. "
                "Use this for questions about code architecture, implementations, or repository contents."
            ),
            args_schema=_RetrieveGithubArgs,
            coroutine=_retrieve_github_context,
        ),
    ]
