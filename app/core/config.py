from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def to_sqlalchemy_url(url: str) -> str:
    """Supabase memberi URL postgres:// atau postgresql://; paksa driver psycopg 3."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    supabase_auth_url: str
    supabase_publishable_key: str = ""
    auth_jwt_issuer: str = ""
    cors_origins: list[str] = []

    llm_provider: Literal["groq", "deepseek"] = "groq"
    groq_api_key: str = ""
    deepseek_api_key: str = ""
    llm_model: str = ""
    agent_auto_run: bool = False

    @property
    def sqlalchemy_url(self) -> str:
        return to_sqlalchemy_url(self.database_url)

    @property
    def auth_url(self) -> str:
        return self.supabase_auth_url.rstrip("/")

    @property
    def jwt_issuer(self) -> str:
        return self.auth_jwt_issuer or self.auth_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
