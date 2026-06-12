from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Devtalk AI Backend"
    APP_ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:3000"
    # Comma-separated list of allowed CORS origins. Overrides FRONTEND_URL when set.
    # Example: https://myapp.vercel.app,https://myapp-preview.vercel.app
    ALLOWED_ORIGINS: str = ""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    DEFAULT_AI_PROVIDER: str = "local"

    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: str = ""
    LANGSMITH_PROJECT: str = "devtalk-ai-local"
    LANGSMITH_ENDPOINT: str = "https://api.smith.langchain.com"

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    ENABLE_PERSISTENCE: bool = False
    DEV_USER_ID: str = "dev-user"

    GEMINI_EMBEDDING_MODEL: str = "models/text-embedding-004"
    ENABLE_VECTOR_RAG: bool = False
    RAG_TOP_K: int = 4
    RAG_SIMILARITY_THRESHOLD: float = 0.5

    # Native model tool calling (requires GEMINI_API_KEY and provider="gemini")
    # When true, Gemini decides which tools to call based on the conversation.
    # When false (default), deterministic keyword-based routing is used.
    ENABLE_NATIVE_TOOL_CALLING: bool = False

    # Rate limiting and budget controls (requires ENABLE_PERSISTENCE=true to enforce)
    ENABLE_RATE_LIMITING: bool = False
    DAILY_MESSAGE_LIMIT: int = 100
    DAILY_TOKEN_LIMIT: int = 200000
    DAILY_COST_LIMIT: float = 1.00
    MAX_FILE_UPLOADS_PER_DAY: int = 20
    MAX_REPO_IMPORTS_PER_DAY: int = 5
    MAX_REPO_FILES_PER_IMPORT: int = 50


settings = Settings()
