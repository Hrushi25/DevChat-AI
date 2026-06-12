# Skill: LangGraph Agent Design

Reference guide for building and extending the AI agent in Devtalk AI.

## Core Concepts

LangGraph builds a stateful, directed graph of nodes. Each node is a pure function that reads from and writes to a shared `state` dict. The graph is compiled into a `Runnable` and invoked per-request.

```
[START] → retrieve_history → call_llm → persist_response → [END]
                                  ↓
                           stream tokens (SSE)
```

## State Definition

Define state as a `TypedDict`. All nodes read from and return partial updates to this dict.

```python
# app/agent/state.py
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage
import operator

class AgentState(TypedDict):
    chat_id: str
    user_id: str
    user_message: str
    history: Annotated[list[BaseMessage], operator.add]  # append-only
    response_tokens: list[str]
    final_response: str
```

The `Annotated[list, operator.add]` pattern means each node can return a partial list and LangGraph merges them — never overwrite history accidentally.

## Graph Definition

```python
# app/agent/graph.py
from langgraph.graph import StateGraph, START, END
from app.agent.state import AgentState
from app.agent.nodes import retrieve_history, call_llm, persist_response

def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("retrieve_history", retrieve_history)
    graph.add_node("call_llm", call_llm)
    graph.add_node("persist_response", persist_response)

    graph.add_edge(START, "retrieve_history")
    graph.add_edge("retrieve_history", "call_llm")
    graph.add_edge("call_llm", "persist_response")
    graph.add_edge("persist_response", END)

    return graph.compile()

agent = build_graph()
```

## Node Functions

Each node is an `async def` that takes the full state and returns a dict of the state keys it updated.

```python
# app/agent/nodes.py
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from app.agent.state import AgentState
from app.db.client import get_supabase
from app.config import settings

SYSTEM_PROMPT = """You are Devtalk AI, a coding and document assistant.
Help the user with code questions, debugging, architecture decisions, and document analysis.
Be concise and precise. Use code blocks for all code."""

async def retrieve_history(state: AgentState) -> dict:
    client = get_supabase()
    result = (
        client.table("messages")
        .select("role, content")
        .eq("chat_id", state["chat_id"])
        .order("created_at", desc=False)
        .limit(settings.chat_history_limit)
        .execute()
    )
    messages = []
    for row in result.data:
        if row["role"] == "user":
            messages.append(HumanMessage(content=row["content"]))
        else:
            messages.append(AIMessage(content=row["content"]))
    messages.append(HumanMessage(content=state["user_message"]))
    return {"history": messages}

async def call_llm(state: AgentState) -> dict:
    llm = ChatAnthropic(
        model=settings.llm_model,
        api_key=settings.anthropic_api_key,
        streaming=True,
    )
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["history"]
    response = await llm.ainvoke(messages)
    return {"final_response": response.content}

async def persist_response(state: AgentState) -> dict:
    client = get_supabase()
    # Save user message
    client.table("messages").insert({
        "chat_id": state["chat_id"],
        "role": "user",
        "content": state["user_message"],
    }).execute()
    # Save assistant response
    client.table("messages").insert({
        "chat_id": state["chat_id"],
        "role": "assistant",
        "content": state["final_response"],
    }).execute()
    return {}
```

## Streaming Integration

To stream tokens to the FastAPI `StreamingResponse`, use `astream_events`:

```python
# app/agent/graph.py
async def run_agent_stream(chat_id: str, user_id: str, user_message: str):
    initial_state = AgentState(
        chat_id=chat_id,
        user_id=user_id,
        user_message=user_message,
        history=[],
        response_tokens=[],
        final_response="",
    )
    async for event in agent.astream_events(initial_state, version="v2"):
        kind = event["event"]
        if kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            if chunk.content:
                token = chunk.content
                yield f"data: {token}\n\n"
    yield "data: [DONE]\n\n"
```

`astream_events` emits granular events including per-token `on_chat_model_stream` events.

## Conditional Routing (Future)

For routing logic (e.g., detect if user is asking about a document vs. code):

```python
def route_intent(state: AgentState) -> str:
    if state.get("has_document"):
        return "rag_retrieval"
    return "call_llm"

graph.add_conditional_edges(
    "retrieve_history",
    route_intent,
    {"rag_retrieval": "rag_retrieval", "call_llm": "call_llm"},
)
```

## LangSmith Tracing

Enable by setting env vars — no code change needed:
```
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=ls__...
LANGCHAIN_PROJECT=devtalk-ai-dev
```

To add custom metadata to a trace:

```python
from langchain_core.runnables import RunnableConfig

config = RunnableConfig(
    metadata={"chat_id": chat_id, "user_id": user_id},
    tags=["production", "chat"],
)
async for event in agent.astream_events(state, config=config, version="v2"):
    ...
```

This allows filtering traces by `chat_id` or `user_id` in the LangSmith UI.

## Checkpointing (Phase 2+)

For long sessions, use LangGraph's checkpointing to persist graph state:

```python
from langgraph.checkpoint.postgres import PostgresSaver

checkpointer = PostgresSaver.from_conn_string(settings.supabase_db_url)
agent = build_graph().compile(checkpointer=checkpointer)

# Pass thread_id to resume a graph at its last checkpoint
config = {"configurable": {"thread_id": chat_id}}
agent.ainvoke(state, config=config)
```

## Testing Nodes in Isolation

```python
# tests/agent/test_nodes.py
import pytest
from app.agent.nodes import retrieve_history
from app.agent.state import AgentState

@pytest.mark.asyncio
async def test_retrieve_history_returns_messages(test_chat_with_messages):
    state = AgentState(chat_id=test_chat_with_messages.id, user_id="test", user_message="hi", history=[], response_tokens=[], final_response="")
    result = await retrieve_history(state)
    assert len(result["history"]) > 0
```

## Extending the Graph

When adding a new node:
1. Define a new `async def` in `nodes.py` with typed state input/output.
2. Add the node to `graph.py` with `graph.add_node`.
3. Wire edges appropriately.
4. Add a unit test for the node in isolation.
5. Add a LangSmith eval (see `.claude/skills/langsmith-eval/SKILL.md`).