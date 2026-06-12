import json
import logging
from typing import Any, AsyncGenerator, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.schemas.chat import MessageItem
from app.services.ai_providers import get_provider
from app.services.ai_providers.base import BaseAIProvider, ProviderError
from app.services.token_usage import build_usage

logger = logging.getLogger(__name__)

_ALLOWED_PROVIDERS = frozenset(("local", "gemini"))

# Providers that expose get_llm() and can bind LangChain tools.
_PROVIDERS_WITH_TOOL_SUPPORT: frozenset[str] = frozenset({"gemini"})


class ChatState(TypedDict):
    # ── Core request fields ──────────────────────────────────────────────────
    message: str
    messages: list[dict[str, str]] | None
    file_context: dict[str, str] | None      # raw fallback from request body
    file_id: str | None                       # DB file reference (triggers tool retrieval)
    user_id: str
    chat_id_for_rag: str | None              # chat context for cross-file retrieval
    rag_top_k: int
    provider: str
    # ── Response fields ──────────────────────────────────────────────────────
    reply: str | None
    usage: dict[str, Any] | None
    error: str | None
    error_status: int | None
    # ── Deterministic tool calling fields ────────────────────────────────────
    tool_calls: list[dict]       # specs decided by decide_tools node
    tool_results: list[dict]     # outcomes from execute_tools node
    retrieved_context: str | None  # formatted context set by execute_tools
    sources: list[dict]          # chunk attribution returned to the client
    rag_metadata: dict | None    # {"used": True, "mode": ..., "chunk_count": N}
    github_context: dict | None  # populated when GitHub-imported files are used
    # ── Native model tool calling fields ─────────────────────────────────────
    model_tool_calls: list[dict]    # tool call specs from model's first-pass response
    model_tool_results: list[dict]  # {"name": str, "call_id": str, "content": str}
    tools_called_by_model: list[str]  # names of tools the model actually invoked
    native_tool_calling_used: bool    # True when the native path ran


def _validate(message: str, provider_name: str) -> str | None:
    if not message.strip():
        return "message must not be empty"
    if provider_name not in _ALLOWED_PROVIDERS:
        return f"unsupported provider: {provider_name}"
    return None


def _to_message_items(messages: list[dict[str, str]] | None) -> list[MessageItem] | None:
    if not messages:
        return None
    return [MessageItem(**m) for m in messages]


def build_messages_with_file_context(
    messages: list[dict[str, str]] | None,
    file_context: dict[str, str] | None,
) -> list[dict[str, str]] | None:
    """Prepend a system message describing the uploaded file when file_context is present."""
    if not file_context:
        return messages

    system_content = (
        "You are answering with access to an uploaded file.\n\n"
        f"File name: {file_context['filename']}\n\n"
        f"File content:\n{file_context['content']}\n\n"
        "Instructions:\n"
        "- Use the uploaded file when relevant.\n"
        "- If the answer is not in the file, say that the uploaded file does not contain that information.\n"
        "- Do not invent file contents."
    )
    system_msg: dict[str, str] = {"role": "system", "content": system_content}
    return [system_msg] + (messages or [])


def _build_lc_messages(state: ChatState) -> list[Any]:
    """
    Build a LangChain message list from graph state for native tool calling.

    Priority for context injection mirrors call_provider:
    1. retrieved_context (from prior execute_tools run)
    2. file_context (raw content from request body)
    3. No context — use conversation history only
    """
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

    result: list[Any] = []

    if state.get("retrieved_context"):
        result.append(SystemMessage(content=state["retrieved_context"]))
    elif state.get("file_context"):
        fc = state["file_context"]
        result.append(SystemMessage(content=(
            "You have access to an uploaded file.\n\n"
            f"File: {fc['filename']}\n\nContent:\n{fc['content']}"
        )))

    for msg in state.get("messages") or []:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            result.append(SystemMessage(content=content))
        elif role == "assistant":
            result.append(AIMessage(content=content))
        else:
            result.append(HumanMessage(content=content))

    if not state.get("messages"):
        result.append(HumanMessage(content=state["message"]))

    return result


def _extract_lc_usage(
    state: ChatState,
    response: Any,
    provider: BaseAIProvider,
) -> dict[str, Any]:
    """Extract token usage from a LangChain response, falling back to estimation."""
    meta = getattr(response, "usage_metadata", None)
    if meta is not None:
        return {
            "input_tokens": meta.get("input_tokens", 0),
            "output_tokens": meta.get("output_tokens", 0),
            "total_tokens": meta.get("total_tokens", 0),
            "provider": provider.provider_name,
            "model": provider.model_name,
            "estimated_cost": 0.0,
        }
    usage = build_usage(
        state.get("message") or "",
        str(getattr(response, "content", "")),
        provider.provider_name,
        provider.model_name,
    )
    return usage.model_dump()


# ── Graph nodes ────────────────────────────────────────────────────────────────


def validate_input(state: ChatState) -> dict[str, Any]:
    error = _validate(state["message"], state["provider"])
    if error:
        return {"error": error, "error_status": 400}
    return {}


def load_context(state: ChatState) -> dict[str, Any]:
    """
    Initialise tool-related state fields so subsequent nodes can rely on them.
    This node is intentionally lightweight — real work happens in execute_tools
    or call_model_with_tools.
    """
    return {
        "tool_calls": state.get("tool_calls") or [],
        "tool_results": state.get("tool_results") or [],
        "retrieved_context": state.get("retrieved_context"),
        "sources": state.get("sources") or [],
        "rag_metadata": state.get("rag_metadata"),
        "github_context": state.get("github_context"),
        "model_tool_calls": state.get("model_tool_calls") or [],
        "model_tool_results": state.get("model_tool_results") or [],
        "tools_called_by_model": state.get("tools_called_by_model") or [],
        "native_tool_calling_used": state.get("native_tool_calling_used") or False,
    }


def decide_tools(state: ChatState) -> dict[str, Any]:
    """Deterministically decide which tools to run for this request."""
    from app.services.tools.tool_router import decide_required_tools

    tools = decide_required_tools(
        message=state["message"],
        file_id=state.get("file_id"),
        chat_id=state.get("chat_id_for_rag"),
    )
    return {"tool_calls": tools}


async def execute_tools(state: ChatState) -> dict[str, Any]:
    """
    Run each tool selected by decide_tools.

    A tool failure is logged and recorded in tool_results but never crashes
    the request — the LLM call proceeds without retrieved context.
    """
    from app.services.tools.file_tools import list_chat_files_tool
    from app.services.tools.rag_tools import retrieve_context_tool

    tool_calls: list[dict] = state.get("tool_calls") or []
    if not tool_calls:
        return {
            "tool_results": [],
            "retrieved_context": None,
            "sources": [],
            "rag_metadata": None,
            "github_context": None,
        }

    tool_results: list[dict] = []
    retrieved_context: str | None = None
    sources: list[dict] = []
    rag_metadata: dict | None = None
    github_context: dict | None = None
    user_id: str = state.get("user_id") or ""

    for spec in tool_calls:
        tool_name = spec.get("name", "")
        try:
            if tool_name == "retrieve_context_tool":
                result = await retrieve_context_tool(
                    user_id=user_id,
                    query=state["message"],
                    file_id=state.get("file_id"),
                    chat_id=state.get("chat_id_for_rag"),
                    top_k=state.get("rag_top_k") or 4,
                )
                tool_results.append(result)
                if result["success"] and result["content"]:
                    retrieved_context = result["content"]
                    sources = result["metadata"].get("sources", [])
                    rag_metadata = {
                        "used": True,
                        "mode": result["metadata"].get("mode", "keyword"),
                        "chunk_count": result["metadata"].get("chunk_count", 0),
                    }

            elif tool_name == "list_chat_files_tool":
                result = await list_chat_files_tool(
                    user_id=user_id,
                    chat_id=state.get("chat_id_for_rag") or "",
                )
                tool_results.append(result)

            elif tool_name == "list_github_files_for_chat_tool":
                from app.services.tools.github_tools import list_github_files_for_chat_tool

                result = await list_github_files_for_chat_tool(
                    user_id=user_id,
                    chat_id=state.get("chat_id_for_rag") or "",
                )
                tool_results.append(result)
                if result["success"]:
                    meta = result["metadata"]
                    if meta.get("file_count", 0) > 0:
                        github_context = {
                            "used": True,
                            "file_count": meta["file_count"],
                            "repo_names": meta.get("repo_names", []),
                            "mode": "imported_files",
                        }

            else:
                logger.warning("Unknown tool requested: %s", tool_name)

        except Exception as exc:
            logger.warning("Tool %s raised an unexpected error: %s", tool_name, exc)
            tool_results.append({
                "tool_name": tool_name,
                "success": False,
                "content": None,
                "metadata": {},
                "error": str(exc),
            })

    return {
        "tool_results": tool_results,
        "retrieved_context": retrieved_context,
        "sources": sources,
        "rag_metadata": rag_metadata,
        "github_context": github_context,
    }


async def call_model_with_tools(state: ChatState) -> dict[str, Any]:
    """
    Native tool calling — first pass.

    Binds all five LangChain tools to the Gemini LLM and invokes it without
    streaming. Three possible outcomes:

    1. Model returned tool_calls → stored in model_tool_calls; graph routes
       to execute_model_tool_calls.
    2. Model replied directly (no tool calls) → reply and usage set; graph
       routes to build_response.
    3. Any exception → falls back to deterministic routing by setting
       tool_calls and clearing model_tool_calls; graph routes to decide_tools.
    """
    from app.services.tools.langchain_tools import build_langchain_tools

    provider = get_provider(state["provider"])

    if not hasattr(provider, "get_llm"):
        # Provider doesn't support native tool calling — use deterministic path.
        from app.services.tools.tool_router import decide_required_tools

        tools = decide_required_tools(
            message=state["message"],
            file_id=state.get("file_id"),
            chat_id=state.get("chat_id_for_rag"),
        )
        return {
            "tool_calls": tools,
            "model_tool_calls": [],
            "native_tool_calling_used": False,
        }

    try:
        tools = build_langchain_tools(
            user_id=state.get("user_id") or "",
            file_id=state.get("file_id"),
            chat_id=state.get("chat_id_for_rag"),
            rag_top_k=state.get("rag_top_k") or 4,
        )
        llm_with_tools = provider.get_llm().bind_tools(tools)
        lc_messages = _build_lc_messages(state)

        response = await llm_with_tools.ainvoke(lc_messages)
        model_tool_calls = list(getattr(response, "tool_calls", []) or [])

        if model_tool_calls:
            return {
                "model_tool_calls": model_tool_calls,
                "native_tool_calling_used": True,
            }

        # Model answered directly without requesting any tools.
        usage = _extract_lc_usage(state, response, provider)
        return {
            "reply": str(response.content),
            "usage": usage,
            "model_tool_calls": [],
            "tools_called_by_model": [],
            "native_tool_calling_used": True,
        }

    except Exception as exc:
        logger.warning(
            "Native tool calling failed (%s) — falling back to deterministic routing", exc
        )
        from app.services.tools.tool_router import decide_required_tools

        tools_det = decide_required_tools(
            message=state["message"],
            file_id=state.get("file_id"),
            chat_id=state.get("chat_id_for_rag"),
        )
        return {
            "tool_calls": tools_det,
            "model_tool_calls": [],
            "native_tool_calling_used": False,
        }


async def execute_model_tool_calls(state: ChatState) -> dict[str, Any]:
    """
    Execute tool calls that the model requested in its first-pass response.

    Unknown tool names are rejected with a safe error string — never executed.
    Individual tool failures are captured as error strings and do not crash
    the request; the model receives the error content in the second pass.
    """
    from app.services.tools.langchain_tools import _ALLOWED_TOOL_NAMES, build_langchain_tools

    model_tool_calls: list[dict] = state.get("model_tool_calls") or []
    if not model_tool_calls:
        return {"model_tool_results": [], "tools_called_by_model": []}

    tools = build_langchain_tools(
        user_id=state.get("user_id") or "",
        file_id=state.get("file_id"),
        chat_id=state.get("chat_id_for_rag"),
        rag_top_k=state.get("rag_top_k") or 4,
    )
    tool_map = {t.name: t for t in tools}

    results: list[dict] = []
    called: list[str] = []
    rag_used = False

    for tc in model_tool_calls:
        name = tc.get("name", "")
        call_id = tc.get("id", "")
        args = tc.get("args", {})

        if name not in _ALLOWED_TOOL_NAMES:
            logger.warning("Model requested unknown tool %r — rejecting", name)
            results.append({
                "name": name,
                "call_id": call_id,
                "content": f"Tool '{name}' is not available.",
            })
            continue

        tool = tool_map.get(name)
        if not tool:
            results.append({"name": name, "call_id": call_id, "content": "Tool not found."})
            continue

        try:
            output = await tool.ainvoke(args)
            results.append({"name": name, "call_id": call_id, "content": str(output)})
            called.append(name)
            if name in ("retrieve_context", "retrieve_github_repo_context"):
                rag_used = True
        except Exception as exc:
            logger.warning("Tool %s execution failed: %s", name, exc)
            results.append({
                "name": name,
                "call_id": call_id,
                "content": f"Tool execution failed: {exc}",
            })

    # Surface lightweight metadata so the response mirrors the deterministic path.
    rag_metadata: dict | None = {"used": True, "mode": "native_tool_calling", "chunk_count": 0} if rag_used else None

    return {
        "model_tool_results": results,
        "tools_called_by_model": called,
        "rag_metadata": rag_metadata,
    }


async def tool_result_to_model(state: ChatState) -> dict[str, Any]:
    """
    Native tool calling — second pass.

    Rebuilds the full LangChain message sequence (original messages +
    AIMessage with tool_calls + ToolMessages) and calls the model again
    without tools to get the final grounded response.
    """
    from langchain_core.messages import AIMessage, ToolMessage

    provider = get_provider(state["provider"])

    if not hasattr(provider, "get_llm"):
        return {"error": "Provider does not support native tool calling.", "error_status": 500}

    try:
        lc_messages = _build_lc_messages(state)

        # Append the model's first-pass response (with tool_calls attached).
        model_tool_calls = state.get("model_tool_calls") or []
        lc_messages = lc_messages + [AIMessage(content="", tool_calls=model_tool_calls)]

        # Append each tool result as a ToolMessage.
        for result in state.get("model_tool_results") or []:
            lc_messages.append(
                ToolMessage(
                    content=result["content"],
                    tool_call_id=result["call_id"],
                    name=result["name"],
                )
            )

        response = await provider.get_llm().ainvoke(lc_messages)
        usage = _extract_lc_usage(state, response, provider)
        return {"reply": str(response.content), "usage": usage}

    except ProviderError as exc:
        return {"error": str(exc), "error_status": exc.status_code}
    except Exception as exc:
        logger.warning("tool_result_to_model failed: %s", exc)
        return {"error": f"Tool result processing failed: {exc}", "error_status": 500}


async def call_provider(state: ChatState) -> dict[str, Any]:
    """
    Call the AI provider with the assembled context.

    Priority for context injection:
    1. retrieved_context (from execute_tools) — prepended as a plain system message.
    2. file_context (raw content from request body) — wrapped in the standard system prompt.
    3. No context.
    """
    provider = get_provider(state["provider"])

    if state.get("retrieved_context"):
        context_msg: dict[str, str] = {
            "role": "system",
            "content": state["retrieved_context"],
        }
        messages_with_context: list[dict[str, str]] | None = [context_msg] + (
            state.get("messages") or []
        )
    else:
        messages_with_context = build_messages_with_file_context(
            state.get("messages"), state.get("file_context")
        )

    msg_items = _to_message_items(messages_with_context)
    try:
        result = await provider.generate_reply(state["message"], msg_items)
        return {"reply": result.text, "usage": result.usage.model_dump()}
    except ProviderError as exc:
        return {"error": str(exc), "error_status": exc.status_code}


def build_response(_state: ChatState) -> dict[str, Any]:
    return {}


# ── Routing ────────────────────────────────────────────────────────────────────


def _route_after_validate(state: ChatState) -> str:
    return "build_response" if state.get("error") else "load_context"


def _route_after_load_context(state: ChatState) -> str:
    from app.core.config import settings

    if (
        settings.ENABLE_NATIVE_TOOL_CALLING
        and state.get("provider") in _PROVIDERS_WITH_TOOL_SUPPORT
    ):
        return "call_model_with_tools"
    return "decide_tools"


def _route_after_call_model_with_tools(state: ChatState) -> str:
    """
    Three-way route after the native tool calling first pass:
    - reply set → model answered directly, skip to build_response
    - model_tool_calls present → execute those tool calls
    - otherwise → native path failed, fall back to deterministic routing
    """
    if state.get("reply") is not None:
        return "build_response"
    if state.get("model_tool_calls"):
        return "execute_model_tool_calls"
    return "decide_tools"


# ── Graph construction ─────────────────────────────────────────────────────────


def _build() -> CompiledStateGraph:
    graph: StateGraph = StateGraph(ChatState)

    # Existing nodes
    graph.add_node("validate_input", validate_input)
    graph.add_node("load_context", load_context)
    graph.add_node("decide_tools", decide_tools)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("call_provider", call_provider)
    graph.add_node("build_response", build_response)

    # Native tool calling nodes
    graph.add_node("call_model_with_tools", call_model_with_tools)
    graph.add_node("execute_model_tool_calls", execute_model_tool_calls)
    graph.add_node("tool_result_to_model", tool_result_to_model)

    # Edges — deterministic path
    graph.add_edge(START, "validate_input")
    graph.add_conditional_edges("validate_input", _route_after_validate)
    graph.add_conditional_edges("load_context", _route_after_load_context)
    graph.add_edge("decide_tools", "execute_tools")
    graph.add_edge("execute_tools", "call_provider")
    graph.add_edge("call_provider", "build_response")
    graph.add_edge("build_response", END)

    # Edges — native tool calling path
    graph.add_conditional_edges("call_model_with_tools", _route_after_call_model_with_tools)
    graph.add_edge("execute_model_tool_calls", "tool_result_to_model")
    graph.add_edge("tool_result_to_model", "build_response")

    return graph.compile()


chat_graph: CompiledStateGraph = _build()


# ── Streaming helpers ──────────────────────────────────────────────────────────


def _build_lc_messages_from_parts(
    message: str,
    messages: list[dict[str, str]] | None,
    file_context: dict[str, str] | None,
) -> list[Any]:
    """Build LangChain messages from raw parts (used in the streaming path)."""
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

    result: list[Any] = []

    if file_context:
        result.append(SystemMessage(content=(
            "You have access to an uploaded file.\n\n"
            f"File: {file_context['filename']}\n\nContent:\n{file_context['content']}"
        )))

    if messages:
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                result.append(SystemMessage(content=content))
            elif role == "assistant":
                result.append(AIMessage(content=content))
            else:
                result.append(HumanMessage(content=content))
    else:
        result.append(HumanMessage(content=message))

    return result


# ── Streaming (async generators) ───────────────────────────────────────────────


async def stream_chat_response(
    message: str,
    provider_name: str,
    messages: list[dict[str, str]] | None = None,
    file_context: dict[str, str] | None = None,
) -> AsyncGenerator[str, None]:
    """
    Validate inputs then stream SSE events from the selected provider.

    Context injection mirrors call_provider: raw file_context is wrapped in
    a system message when present. (Retrieved context is injected upstream
    by the streaming route before this generator is invoked.)

    Yields:
        data: {"type": "text-delta", "content": "..."}
        data: {"type": "finish",     "usage": {...}}
        data: {"type": "error",      "message": "..."}
    """
    error = _validate(message, provider_name)
    if error:
        yield f"data: {json.dumps({'type': 'error', 'message': error})}\n\n"
        yield f"data: {json.dumps({'type': 'finish', 'usage': None})}\n\n"
        return

    provider = get_provider(provider_name)
    messages_with_context = build_messages_with_file_context(messages, file_context)
    msg_items = _to_message_items(messages_with_context)
    try:
        gen = provider.stream_reply(message, msg_items)
    except ProviderError as exc:
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
        yield f"data: {json.dumps({'type': 'finish', 'usage': None})}\n\n"
        return

    full_text = ""
    try:
        async for chunk in gen:
            full_text += chunk
            yield f"data: {json.dumps({'type': 'text-delta', 'content': chunk})}\n\n"
    except ProviderError as exc:
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
        return

    usage = build_usage(message, full_text, provider.provider_name, provider.model_name)
    yield f"data: {json.dumps({'type': 'finish', 'usage': usage.model_dump()})}\n\n"


async def stream_chat_response_with_native_tools(
    message: str,
    provider_name: str,
    messages: list[dict[str, str]] | None = None,
    file_context: dict[str, str] | None = None,
    user_id: str = "dev-user",
    file_id: str | None = None,
    chat_id: str | None = None,
    rag_top_k: int = 4,
) -> AsyncGenerator[str, None]:
    """
    Streaming generator for native model tool calling.

    Phase 1 (non-streaming): Call Gemini with all five tools bound.
      - If the model requests tool calls → execute them safely.
      - If the model answers directly → stream that response word-by-word.
      - On any phase-1 failure → fall back to stream_chat_response().

    Phase 2 (streaming): Stream the model's final response that incorporates
    the tool results via a ToolMessage conversation sequence.

    SSE format is identical to stream_chat_response; the finish event adds:
      "tools_used": ["retrieve_context", ...]

    Yields:
        data: {"type": "text-delta", "content": "..."}
        data: {"type": "finish",     "usage": {...}, "tools_used": [...]}
        data: {"type": "error",      "message": "..."}
    """
    error = _validate(message, provider_name)
    if error:
        yield f"data: {json.dumps({'type': 'error', 'message': error})}\n\n"
        yield f"data: {json.dumps({'type': 'finish', 'usage': None, 'tools_used': []})}\n\n"
        return

    provider = get_provider(provider_name)

    if not hasattr(provider, "get_llm"):
        # Provider doesn't support native tool calling. Fall back to regular
        # streaming and inject tools_used: [] into the finish event so callers
        # always get a consistent SSE interface.
        async for raw in stream_chat_response(message, provider_name, messages, file_context):
            stripped = raw.strip()
            if stripped.startswith("data: "):
                try:
                    evt = json.loads(stripped[6:])
                    if evt.get("type") == "finish":
                        evt.setdefault("tools_used", [])
                        yield f"data: {json.dumps(evt)}\n\n"
                        continue
                except json.JSONDecodeError:
                    pass
            yield raw
        return

    # ── Phase 1: non-streaming first pass with tools ──────────────────────────
    tools_called: list[str] = []
    second_pass_messages: list[Any] | None = None

    try:
        from app.services.tools.langchain_tools import _ALLOWED_TOOL_NAMES, build_langchain_tools
        from langchain_core.messages import AIMessage, ToolMessage

        tools = build_langchain_tools(
            user_id=user_id,
            file_id=file_id,
            chat_id=chat_id,
            rag_top_k=rag_top_k,
        )
        tool_map = {t.name: t for t in tools}
        llm_with_tools = provider.get_llm().bind_tools(tools)

        lc_messages = _build_lc_messages_from_parts(message, messages, file_context)
        first_response: AIMessage = await llm_with_tools.ainvoke(lc_messages)
        model_tool_calls = list(getattr(first_response, "tool_calls", []) or [])

        if not model_tool_calls:
            # Model answered directly — emit its content as text-delta chunks.
            content = str(first_response.content)
            words = content.split()
            for i, word in enumerate(words):
                sep = " " if i < len(words) - 1 else ""
                yield f"data: {json.dumps({'type': 'text-delta', 'content': word + sep})}\n\n"
            usage = build_usage(message, content, provider.provider_name, provider.model_name)
            yield f"data: {json.dumps({'type': 'finish', 'usage': usage.model_dump(), 'tools_used': []})}\n\n"
            return

        # Execute the tool calls the model requested.
        tool_result_messages: list[ToolMessage] = []
        for tc in model_tool_calls:
            name = tc.get("name", "")
            call_id = tc.get("id", "")
            args = tc.get("args", {})

            if name not in _ALLOWED_TOOL_NAMES:
                logger.warning("Native tool calling: unknown tool %r rejected", name)
                content_str = f"Tool '{name}' is not available."
            else:
                t = tool_map.get(name)
                if t:
                    try:
                        content_str = str(await t.ainvoke(args))
                        tools_called.append(name)
                    except Exception as exc:
                        logger.warning("Tool %s failed during streaming: %s", name, exc)
                        content_str = f"Tool execution failed: {exc}"
                else:
                    content_str = "Tool not found."

            tool_result_messages.append(
                ToolMessage(content=content_str, tool_call_id=call_id, name=name)
            )

        # Build the second-pass message sequence.
        second_pass_messages = lc_messages + [first_response] + tool_result_messages

    except Exception as exc:
        logger.warning(
            "Native tool calling phase 1 failed (%s) — falling back to regular streaming", exc
        )
        async for event in stream_chat_response(message, provider_name, messages, file_context):
            yield event
        return

    # ── Phase 2: stream final response with tool results ─────────────────────
    full_text = ""
    try:
        async for chunk in provider.stream_with_lc_messages(second_pass_messages):
            full_text += chunk
            yield f"data: {json.dumps({'type': 'text-delta', 'content': chunk})}\n\n"
    except ProviderError as exc:
        yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
        yield f"data: {json.dumps({'type': 'finish', 'usage': None, 'tools_used': tools_called})}\n\n"
        return

    usage = build_usage(message, full_text, provider.provider_name, provider.model_name)
    yield f"data: {json.dumps({'type': 'finish', 'usage': usage.model_dump(), 'tools_used': tools_called})}\n\n"
