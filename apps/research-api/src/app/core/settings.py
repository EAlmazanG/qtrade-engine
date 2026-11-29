from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    project_name: str = "qtrade-engine Research"
    app_env: str = "development"
    database_url: str = "sqlite:///./research.sqlite3"
    api_cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    trusted_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "127.0.0.1", "research-api", "testserver"]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
