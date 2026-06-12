import os

from app.core.config import settings


def configure_langsmith() -> dict[str, object]:
    """
    Sets LangSmith env vars so LangChain/LangGraph auto-traces calls.
    Only activates when LANGSMITH_TRACING=true AND LANGSMITH_API_KEY is set.
    Never logs or returns the API key.
    """
    if not settings.LANGSMITH_TRACING or not settings.LANGSMITH_API_KEY:
        return {"enabled": False, "project": None}

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.LANGSMITH_API_KEY
    os.environ["LANGSMITH_PROJECT"] = settings.LANGSMITH_PROJECT
    os.environ["LANGSMITH_ENDPOINT"] = settings.LANGSMITH_ENDPOINT
    # Backward-compat: older LangChain versions read LANGCHAIN_* names
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.LANGSMITH_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = settings.LANGSMITH_PROJECT
    os.environ["LANGCHAIN_ENDPOINT"] = settings.LANGSMITH_ENDPOINT

    return {"enabled": True, "project": settings.LANGSMITH_PROJECT}


def is_langsmith_enabled() -> bool:
    return os.environ.get("LANGSMITH_TRACING") == "true"
