import logging

from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.core.config import settings

logger = logging.getLogger(__name__)


def generate_embedding(text: str) -> list[float]:
    """
    Generate a 3072-dimensional embedding vector for text using Gemini.

    Raises ValueError if GEMINI_API_KEY is not configured.
    Never logs or exposes the API key.
    """
    if not settings.GEMINI_API_KEY:
        raise ValueError(
            "GEMINI_API_KEY is not configured — cannot generate embeddings. "
            "Set GEMINI_API_KEY in your .env file or disable ENABLE_VECTOR_RAG."
        )

    embedder = GoogleGenerativeAIEmbeddings(
        model=settings.GEMINI_EMBEDDING_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
    )
    return embedder.embed_query(text)
