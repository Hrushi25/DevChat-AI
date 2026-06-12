from app.services.ai_providers.base import BaseAIProvider
from app.services.ai_providers.gemini_provider import GeminiProvider
from app.services.ai_providers.local_provider import LocalProvider


def get_provider(name: str) -> BaseAIProvider:
    if name == "gemini":
        return GeminiProvider()
    return LocalProvider()
