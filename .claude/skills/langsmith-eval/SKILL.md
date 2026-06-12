# Skill: LangSmith — Tracing, Evaluation, and Observability

Reference guide for using LangSmith in Devtalk AI for tracing LLM runs and running evals.

## Setup

```bash
# .env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=ls__...
LANGCHAIN_PROJECT=devtalk-ai-dev   # separate projects per env: dev / staging / prod
```

No code changes needed — all LangChain and LangGraph calls are traced automatically when these vars are set.

## Tracing

### Automatic Tracing (LangGraph)

Every graph invocation creates a trace in LangSmith. Each node becomes a child span. Token counts and latency are captured automatically.

### Adding Metadata to Traces

Attach `user_id` and `chat_id` so you can filter traces in the LangSmith UI:

```python
from langchain_core.runnables import RunnableConfig

config = RunnableConfig(
    metadata={
        "chat_id": chat_id,
        "user_id": user_id,
        "environment": settings.app_env,
    },
    tags=[settings.app_env, "chat"],
    run_name=f"chat-{chat_id[:8]}",
)

async for event in agent.astream_events(initial_state, config=config, version="v2"):
    ...
```

### Manual Spans (Custom Functions)

Use `@traceable` to trace non-LangChain functions:

```python
from langsmith import traceable

@traceable(name="retrieve_chunks", run_type="retriever")
async def retrieve_relevant_chunks(query_embedding, user_id, chat_id, top_k=5):
    ...
```

### Trace PII Handling

In production, avoid tracing full message content if messages may contain sensitive user data. Use `hide_inputs`/`hide_outputs`:

```python
config = RunnableConfig(
    metadata={"chat_id": chat_id},
    # Redact full content in production traces
    run_name=f"chat-{chat_id[:8]}",
)
```

Or set globally:

```python
# Only in production — dev traces should have full content for debugging
import os
if settings.app_env == "production":
    os.environ["LANGCHAIN_HIDE_INPUTS"] = "true"
```

## Datasets and Evaluation

### Creating a Dataset

Build a golden dataset of representative user queries + expected behaviour:

```python
from langsmith import Client

client = Client()

dataset = client.create_dataset(
    "devtalk-ai-chat-eval",
    description="Representative chat queries for Devtalk AI",
)

examples = [
    {
        "inputs": {"user_message": "Explain what a React hook is"},
        "outputs": {"contains": ["useState", "useEffect", "function component"]},
    },
    {
        "inputs": {"user_message": "Write a FastAPI route that returns a list of items"},
        "outputs": {"contains": ["@router.get", "list[", "async def"]},
    },
    {
        "inputs": {"user_message": "What is Row-Level Security in Postgres?"},
        "outputs": {"contains": ["RLS", "policy", "auth.uid()"]},
    },
]

client.create_examples(
    inputs=[e["inputs"] for e in examples],
    outputs=[e["outputs"] for e in examples],
    dataset_id=dataset.id,
)
```

### Writing Evaluators

```python
from langsmith.evaluation import LangChainStringEvaluator, evaluate

# Custom evaluator: checks response contains expected keywords
def contains_keywords(run, example) -> dict:
    response = run.outputs.get("final_response", "")
    expected = example.outputs.get("contains", [])
    hits = sum(1 for kw in expected if kw.lower() in response.lower())
    score = hits / len(expected) if expected else 1.0
    return {"key": "keyword_coverage", "score": score}

# LLM-as-judge evaluator for response quality
llm_judge = LangChainStringEvaluator(
    "criteria",
    config={
        "criteria": {
            "helpfulness": "Is the response helpful and accurate for a developer?",
            "conciseness": "Is the response concise without omitting important details?",
            "code_quality": "If the response contains code, is it syntactically correct and idiomatic?",
        }
    },
)
```

### Running an Evaluation

```python
from langsmith.evaluation import evaluate
from app.agent.graph import agent
from langchain_core.runnables import RunnableConfig

async def run_chat(inputs: dict) -> dict:
    state = {
        "chat_id": "eval-run",
        "user_id": "eval-user",
        "user_message": inputs["user_message"],
        "history": [],
        "response_tokens": [],
        "final_response": "",
    }
    result = await agent.ainvoke(state)
    return {"final_response": result["final_response"]}

results = evaluate(
    run_chat,
    data="devtalk-ai-chat-eval",
    evaluators=[contains_keywords, llm_judge],
    experiment_prefix="claude-sonnet-4-6",
    metadata={"model": settings.llm_model},
)

print(results.to_pandas()[["input", "keyword_coverage", "helpfulness"]].head())
```

Run evaluations in a CI script or Jupyter notebook — not in the main application.

### Monitoring Metrics

Key metrics to watch in the LangSmith dashboard:

| Metric | Where to find | Alert threshold |
|--------|--------------|-----------------|
| P95 latency | Traces → filter by project | > 10s for chat |
| Token usage (input + output) | Traces → aggregate | Watch for spikes (cost) |
| Error rate | Traces → filter by error | > 1% |
| Keyword coverage score | Experiments | < 0.8 |
| LLM-judge helpfulness | Experiments | < 3.5/5 |

### Regression Testing with Evals

Before merging a prompt change or model upgrade:

1. Run the eval suite against the current model: `experiment_prefix="baseline"`
2. Apply the change.
3. Run again: `experiment_prefix="candidate"`
4. Compare experiments in LangSmith UI or via the SDK:

```python
from langsmith import Client

client = Client()
experiments = client.list_runs(project_name="devtalk-ai-dev", filter='has_feedback_keys=["helpfulness"]')
```

A model change should not be merged if helpfulness score drops by more than 0.2 points.

## Cost Monitoring

LangSmith automatically tracks token usage per run. To alert on cost:

```python
@traceable
async def call_llm_with_budget_check(state):
    # Check monthly usage before invoking (Phase 2+)
    ...
```

Export daily usage to a spreadsheet or dashboard by pulling from the LangSmith API.

## Useful LangSmith CLI Commands

```bash
# Install
pip install langsmith

# Verify connection
langsmith env

# Pull a dataset for offline inspection
python -c "from langsmith import Client; c=Client(); print(list(c.list_examples(dataset_name='devtalk-ai-chat-eval')))"
```