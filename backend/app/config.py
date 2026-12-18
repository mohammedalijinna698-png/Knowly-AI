from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Knowly AI API")
    app_env: str = Field(default="development")
    host: str = Field(default="127.0.0.1")
    port: int = Field(default=8000, ge=1, le=65535)

    database_url: str = Field(..., min_length=1)

    jwt_secret_key: str = Field(..., min_length=16)
    jwt_algorithm: str = Field(default="HS256")
    jwt_expire_minutes: int = Field(default=60, ge=1)
    jwt_remember_expire_minutes: int = Field(default=10080, ge=60)

    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,https://knowly-ai-fu4e.vercel.app"
    )
    upload_dir: str = Field(default="uploads")
    max_file_size_mb: int = Field(default=15, ge=1, le=100)

    # Document chunking
    chunk_size_chars: int = Field(default=1000, ge=200, le=8000)
    chunk_overlap_chars: int = Field(default=200, ge=0, le=2000)

    # Configurable LLM provider (openai | gemini | ollama)
    llm_provider: str = Field(default="openai")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="gpt-4o-mini")
    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_timeout_seconds: int = Field(default=60, ge=5, le=300)

    # Multi-provider credentials & runtime model selection
    gemini_api_key: str = Field(default="")
    gemini_base_url: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta"
    )
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    allow_runtime_model_selection: bool = Field(default=True)
    available_llm_models: str = Field(default="")

    # AI fallback configuration
    ai_fallback_enabled: bool = Field(default=True)
    ai_fallback_provider: str = Field(default="")
    ai_fallback_model: str = Field(default="")
    ai_local_extractive_fallback: bool = Field(default=False)

    # Configurable Embedding provider (openai | gemini | ollama)
    embedding_provider: str = Field(default="openai")
    embedding_api_key: str = Field(default="")
    embedding_model: str = Field(default="text-embedding-3-small")
    embedding_base_url: str = Field(default="https://api.openai.com/v1")
    embedding_dimensions: int = Field(default=1536, ge=64, le=4096)

    # RAG retrieval & context settings
    rag_top_k: int = Field(default=5, ge=1, le=25)
    rag_min_similarity: float = Field(default=0.20, ge=0.0, le=1.0)
    rag_history_messages: int = Field(default=20, ge=0, le=100)
    rag_context_max_chars: int = Field(default=12000, ge=2000, le=60000)

    # Admin, Billing, Memory, Search, Cache & Backup settings
    admin_emails: str = Field(default="")
    redis_url: str = Field(default="")
    cache_ttl_seconds: int = Field(default=300, ge=10, le=86400)
    web_search_timeout_seconds: int = Field(default=10, ge=2, le=60)
    backup_dir: str = Field(default="backups")
    stripe_secret_key: str = Field(default="")
    stripe_webhook_secret: str = Field(default="")
    free_plan_daily_tokens: int = Field(default=50000, ge=1000)
    pro_plan_daily_tokens: int = Field(default=1000000, ge=10000)
    max_media_size_mb: int = Field(default=25, ge=1, le=200)

    # Rate limiting
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_auth_per_min: int = Field(default=20, ge=1, le=10000)
    rate_limit_ai_per_min: int = Field(default=30, ge=1, le=10000)
    rate_limit_default_per_min: int = Field(default=120, ge=1, le=10000)

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        url = value.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        if url.startswith("sqlite:///./"):
            rel_path = url[len("sqlite:///./") :]
            resolved = (BACKEND_ROOT / rel_path).resolve()
            return f"sqlite:///{resolved.as_posix()}"
        return url

    @property
    def cors_origin_list(self) -> List[str]:
        required_origins = (
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "https://knowly-ai-fu4e.vercel.app",
        )
        origins: List[str] = []
        for raw_origin in (*self.cors_origins.split(","), *required_origins):
            cleaned = raw_origin.strip().rstrip("/")
            if not cleaned or cleaned == "*":
                continue
            if cleaned not in origins:
                origins.append(cleaned)
        return origins

    @property
    def upload_path(self) -> Path:
        raw_path = Path(self.upload_dir)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_ROOT / raw_path).resolve()

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def available_llm_model_list(self) -> List[str]:
        return [
            item.strip()
            for item in self.available_llm_models.split(",")
            if item.strip()
        ]

    @property
    def admin_email_list(self) -> List[str]:
        return [
            item.strip().lower()
            for item in self.admin_emails.split(",")
            if item.strip()
        ]

    @property
    def backup_path(self) -> Path:
        raw_path = Path(self.backup_dir)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_ROOT / raw_path).resolve()

    @property
    def max_media_size_bytes(self) -> int:
        return self.max_media_size_mb * 1024 * 1024


settings = Settings()
