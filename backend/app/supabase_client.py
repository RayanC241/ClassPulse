from functools import lru_cache

from supabase import Client, create_client

from .config import get_settings


@lru_cache
def get_admin_client() -> Client:
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_secret_key)