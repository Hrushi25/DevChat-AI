from typing import Any, TypedDict


class ToolResult(TypedDict):
    tool_name: str
    success: bool
    content: str | None
    metadata: dict[str, Any]
    error: str | None


def make_error(tool_name: str, message: str) -> ToolResult:
    """Convenience constructor for a failed ToolResult."""
    return {
        "tool_name": tool_name,
        "success": False,
        "content": None,
        "metadata": {},
        "error": message,
    }
