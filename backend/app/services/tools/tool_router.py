_CONTEXT_KEYWORDS: frozenset[str] = frozenset({
    "file", "document", "uploaded", "code", "source",
    "function", "class", "method",
})

_GITHUB_KEYWORDS: frozenset[str] = frozenset({
    "github", "repo", "repository", "codebase", "architecture",
    "folder", "implementation", "indexed", "imported",
})


def decide_required_tools(
    message: str,
    file_id: str | None,
    chat_id: str | None,
) -> list[dict]:
    """
    Deterministically decide which internal tools to call for a given request.

    Rules (evaluated in order):
    1. If file_id is present → always call retrieve_context_tool.
    2. If chat_id is present and the message contains GitHub-related keywords →
       call list_github_files_for_chat_tool then retrieve_context_tool.
    3. If chat_id is present and the message contains general context keywords →
       call list_chat_files_tool then retrieve_context_tool.
    4. Otherwise → no tools.

    This is deterministic routing, not LLM-driven tool selection.
    """
    if file_id:
        return [{"name": "retrieve_context_tool"}]

    if chat_id:
        words = set(message.lower().split())
        if words & _GITHUB_KEYWORDS:
            return [
                {"name": "list_github_files_for_chat_tool"},
                {"name": "retrieve_context_tool"},
            ]
        if words & _CONTEXT_KEYWORDS:
            return [
                {"name": "list_chat_files_tool"},
                {"name": "retrieve_context_tool"},
            ]

    return []
