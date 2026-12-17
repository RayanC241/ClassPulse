from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str
    supabase_secret_key: str

    # Groq / OpenAI-compatible AI settings
    groq_api_key: str = ""
    ai_base_url: str = "https://api.groq.com/openai/v1"
    ai_model: str = "openai/gpt-oss-120b"

    # Keep old Gemini fields optional so existing imports don't crash yet
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash"


@lru_cache
def get_settings() -> Settings:
    return Settings()