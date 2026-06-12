from typing import Any

from supabase import Client, create_client

from app.core.config import settings

# Lazily initialised on first call — never created if env vars are missing.
_client: Client | None = None


def get_supabase_client() -> Client | None:
    """Return the shared Supabase client, or None if not configured.

    The service role key is read from settings and never logged or returned.
    """
    global _client
    if _client is None and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
    return _client


def is_persistence_enabled() -> bool:
    """True only when ENABLE_PERSISTENCE=true AND Supabase is configured."""
    return bool(settings.ENABLE_PERSISTENCE and get_supabase_client() is not None)


def reset_client_for_testing() -> None:
    """Reset the module-level client singleton. Used only in tests."""
    global _client
    _client = None


# Expose Client type for use in type annotations elsewhere.
SupabaseClient = Any  # avoids importing Client in files that don't need it
