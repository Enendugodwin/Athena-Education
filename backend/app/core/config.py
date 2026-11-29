"""Application configuration.

Every setting is environment driven; nothing is hardcoded per-deployment.
See ``.env.example`` for documentation of each variable.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ---- core ----
    app_name: str = "ATHENA"
    environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    public_api_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    # Preview deployments get a fresh *.vercel.app hostname per commit, so the
    # origin is matched by pattern rather than enumerated.
    cors_origin_regex: str | None = r"^https://([a-z0-9-]+\.)*vercel\.app$"

    # ---- database ----
    database_url: str = "postgresql+psycopg://athena_app:athena_app_pw@localhost:5432/athena"
    database_owner_url: str = "postgresql+psycopg://athena:athena_pw@localhost:5432/athena"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_echo: bool = False
    rls_enabled: bool = True

    # ---- auth ----
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    password_min_length: int = 10
    auth_provider: Literal["local", "supabase"] = "local"
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None

    # ---- redis / jobs ----
    redis_url: str = "redis://localhost:6379/0"
    job_backend: Literal["celery", "inline", "sync"] = "celery"
    job_timeout_seconds: int = 600

    # ---- storage ----
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_root: str = "var/uploads"
    storage_public_base: str = "http://localhost:8000/media"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    upload_max_bytes: int = 25 * 1024 * 1024

    # ---- AI ----
    ai_mode: Literal["live", "offline", "auto"] = "auto"
    ai_provider_order: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["opencode", "openai", "anthropic", "google", "deepseek"]
    )
    ai_request_timeout: float = 120.0
    ai_max_retries: int = 3

    openai_api_key: str | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "alloy"
    openai_whisper_model: str = "whisper-1"

    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_model: str = "claude-3-5-sonnet-latest"

    google_api_key: str | None = None
    google_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    google_model: str = "gemini-1.5-flash"

    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    # ---- OpenCode Go (OpenAI-compatible gateway) ----
    # Text generation requires a stable `x-opencode-session` per conversation,
    # and a client-specific User-Agent; the gateway rejects generic HTTP-library
    # agents and session-less requests.
    opencode_api_key: str | None = None
    opencode_base_url: str = "https://opencode.ai/inference/go/v1"
    opencode_embedding_base_url: str = "https://opencode.ai/inference/go/openai/v1"
    opencode_model: str = "deepseek-v4.1-flash"
    opencode_embedding_model: str = "text-embedding-3-small"
    opencode_user_agent: str = "athena/1.0"
    opencode_usage_url: str = "https://opencode.ai/inference/go/v1/usage"
    # ---- hosted image generation (optional; SVG diagrams are the default) ----
    image_provider: Literal["none", "openai", "opencode"] = "none"
    image_api_key: str | None = None
    image_base_url: str = "https://api.openai.com/v1"
    image_model: str = "gpt-image-1"
    image_size: str = "1024x1024"

    # Photographs from the open web. Diagrams are always rendered locally as SVG
    # (free, labelable); this only adds real photographs, licence-checked.
    image_source: Literal["none", "web", "hosted"] = "web"
    web_image_width: int = 1024
    web_image_max_bytes: int = 6 * 1024 * 1024
    # Wikimedia requires a descriptive agent with contact details: generic agents
    # are rejected with 403. Set your own contact here before deployment.
    web_image_user_agent: str = (
        "AthenaEducation/1.0 (https://github.com/Enendugodwin/Athena-Education; " 
        "+contact: admin@athena.example.org) httpx/0.29"
    )

    opencode_in_price_per_1k: float = 0.00012
    opencode_out_price_per_1k: float = 0.00048

    ollama_base_url: str | None = None
    ollama_model: str = "llama3.1"

    # Deterministic offline provider is always available; it is never presented as a model.
    offline_provider_enabled: bool = True

    # ---- adaptive engine ----
    mastery_foundational_threshold: float = Field(default=0.40, ge=0.0, le=1.0)
    mastery_guided_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    mastery_spacing_days: int = Field(default=3, ge=1, le=90)
    mastery_ema_alpha: float = Field(default=0.55, ge=0.01, le=1.0)

    # ---- limits / privacy ----
    rate_limit_requests: int = 240
    rate_limit_window_seconds: int = 60
    max_translation_blocks: int = 400
    retrieval_top_k: int = 6
    rag_min_score: float = 0.05
    audit_retention_days: int = 730
    student_data_retention_days: int = 1095

    # ---- embeddings ----
    embedding_dimensions: int = 384
    pgvector_enabled: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v: object) -> object:
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @field_validator("ai_provider_order", mode="before")
    @classmethod
    def _split_providers(cls, v: object) -> object:
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def configured_llm_providers(self) -> list[str]:
        available: list[str] = []
        if self.opencode_api_key:
            available.append("opencode")
        if self.openai_api_key:
            available.append("openai")
        if self.anthropic_api_key:
            available.append("anthropic")
        if self.google_api_key:
            available.append("google")
        if self.deepseek_api_key:
            available.append("deepseek")
        if self.ollama_base_url:
            available.append("ollama")
        ordered = [p for p in self.ai_provider_order if p in available]
        ordered += [p for p in available if p not in ordered]
        return ordered


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


