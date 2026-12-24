from typing import Annotated, Optional, ClassVar
from uuid import UUID
from pydantic import HttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from functools import lru_cache

import os

DEFAULT_SECRET_KEY = "supersecretkey_please_change_in_production"

class Settings(BaseSettings):
    env_file: ClassVar[str] = ".env.docker" if os.getenv("ENVIRONMENT") == "container" else ".env"
    model_config = SettingsConfigDict(env_file=env_file, env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True)

    PROJECT_NAME: str = "Melodix AI Piano Platform"
    VERSION: str = "1.0.0"
    # Comma-separated user IDs that see the course pilot; empty means nobody does.
    COURSE_PILOT_STUDENT_IDS: Annotated[frozenset[UUID], NoDecode] = frozenset()
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    FRONTEND_ORIGIN: HttpUrl | None = None

    @field_validator("COURSE_PILOT_STUDENT_IDS", mode="before")
    @classmethod
    def _split_pilot_ids(cls, value):
        return [part.strip() for part in value.split(",") if part.strip()] if isinstance(value, str) else value

    # Core Security
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7 # 7 days

    @model_validator(mode="after")
    def _require_real_secret(self):
        # The default key is public in the source, so tokens signed with it can be forged.
        if self.SECRET_KEY.strip() in {"", DEFAULT_SECRET_KEY} and self.ENVIRONMENT not in {"development", "test"}:
            raise ValueError("Set SECRET_KEY: the default key is only allowed when ENVIRONMENT is development or test.")
        return self

    # Databases & Cache
    DATABASE_URL: str = "sqlite:///./test.db"
    REDIS_URL: str = "redis://redis:6379/0"

    # Storage (MinIO)
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET_NAME: str = "melodix-assets"
    MINIO_USE_SSL: bool = False

    # OAuth configuration group
    class AuthConfig(BaseSettings):
        GOOGLE_CLIENT_ID: str = "955427255350-j8d7eg83h21uf67jmrdja42bgg17jofj.apps.googleusercontent.com"
        GOOGLE_CLIENT_SECRET: str = "placeholder-secret"
        GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"

    auth_config: AuthConfig = AuthConfig()
    OLLAMA_HOST: str = "http://ollama:11434"
    OLLAMA_MODEL: str = "llama3"
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"
    EMBEDDING_DIM: int = 768

    # Celery
    CELERY_BROKER_URL: str = "redis://redis:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://redis:6379/0"

    # Spotify API
    SPOTIFY_CLIENT_ID: Optional[str] = None
    SPOTIFY_CLIENT_SECRET: Optional[str] = None


@lru_cache()
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
