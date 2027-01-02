"""Application settings, loaded from environment variables / .env (12-factor style)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Books API"
    app_version: str = "1.0.0"
    app_description: str = (
        "A demo REST API for managing a book catalogue, backed by a CSV file.\n\n"
        "Built with a layered structure (routes -> services -> repositories) so the "
        "CSV store can later be swapped for a real database."
    )
    # Which deployment this is. "production" turns on stricter startup checks (see below).
    environment: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"
    log_format: str = "text"  # "text" (readable in the terminal) or "json" (for CloudWatch)
    api_v1_prefix: str = "/api/v1"
    books_csv_path: Path = BASE_DIR / "data" / "books.csv"
    # PostgreSQL connection URL. When empty, the app uses the CSV file instead.
    database_url: str | None = None
    # Connection pool. Total connections this app can open = pool_size + max_overflow.
    # Multiply by the number of app instances and keep it under Postgres' max_connections.
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout_seconds: float = Field(default=30.0, gt=0)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60)
    # Comma-separated list of valid API keys (several allow key rotation).
    api_keys: SecretStr | None = None

    # --- CORS (which websites may call this API from a browser) ---
    # Comma-separated list of exact origins, e.g. "https://app.example.com,http://localhost:5173".
    # An origin is scheme + host + port. Never use "*" in production.
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    # Only needed if the front end sends cookies. Our JWT travels in a header, so keep False.
    cors_allow_credentials: bool = False
    cors_allow_methods: str = "GET,POST,PUT,PATCH,DELETE,OPTIONS"
    cors_allow_headers: str = "Authorization,Content-Type,X-API-Key,X-Request-ID"
    # Response headers the browser's JavaScript is allowed to read.
    cors_expose_headers: str = "X-Request-ID,Retry-After"

    # --- JWT login ---
    # Generate with: python -c "import secrets; print(secrets.token_urlsafe(48))"
    # Set APP_JWT_SECRET_KEY in .env only. Never commit it.
    jwt_secret_key: SecretStr | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # --- AI assistant (OpenAI) ---
    # Set APP_OPENAI_API_KEY in your environment or .env file. Never commit it.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    openai_timeout_seconds: float = 30.0
    openai_max_retries: int = 2
    # Used only for the agent (tool calling). This model family rejects tools unless
    # reasoning is "none". Set to an empty value to stop sending it.
    openai_reasoning_effort: str | None = "none"
    # Upper bound on catalogue rows sent to the model as context (cost/latency guard).
    ai_max_books_in_context: int = 200

    # Agent (POST /assistant/agent): the most times the model may be called per question.
    agent_max_steps: int = Field(default=5, ge=1, le=10)

    # --- AI guardrails / rate limiting ---
    ai_max_answer_chars: int = 2000
    # Per-client limit (keyed by IP address) on POST /assistant/ask
    ai_rate_limit_requests: int = 10
    ai_rate_limit_window_seconds: int = 60
    # Global spend guard shared by ALL clients (default: 200 requests per day)
    ai_global_rate_limit_requests: int = 200
    ai_global_rate_limit_window_seconds: int = 86400
    # Shared counter store. Leave unset to count in memory (fine for ONE process).
    # With several copies of the API (or several workers) set it, e.g. redis://redis:6379/0
    redis_url: str | None = None

    @staticmethod
    def _split(value: str) -> list[str]:
        return [item.strip() for item in value.split(",") if item.strip()]

    @property
    def cors_origin_list(self) -> list[str]:
        return self._split(self.cors_origins)

    @property
    def cors_method_list(self) -> list[str]:
        return self._split(self.cors_allow_methods)

    @property
    def cors_header_list(self) -> list[str]:
        return self._split(self.cors_allow_headers)

    @property
    def cors_expose_header_list(self) -> list[str]:
        return self._split(self.cors_expose_headers)

    @model_validator(mode="after")
    def _fail_fast_on_unsafe_settings(self) -> "Settings":
        """Refuse to start with dangerous config, instead of failing later in production."""
        problems: list[str] = []
        secret = self.jwt_secret_key.get_secret_value() if self.jwt_secret_key else ""
        wildcard = "*" in self.cors_origin_list

        # Rules that apply everywhere
        if secret and len(secret) < 32:
            problems.append("APP_JWT_SECRET_KEY must be at least 32 characters")
        if wildcard and self.cors_allow_credentials:
            problems.append('APP_CORS_ORIGINS cannot be "*" when credentials are allowed')

        # Extra rules for production only
        if self.environment == "production":
            if not secret:
                problems.append("APP_JWT_SECRET_KEY is required in production")
            if wildcard:
                problems.append('APP_CORS_ORIGINS must list exact origins, not "*", in production')
            if not self.database_url:
                problems.append("APP_DATABASE_URL is required in production")

        if problems:
            raise ValueError("Unsafe configuration: " + "; ".join(problems))
        return self

    # Every setting can be overridden with an APP_-prefixed env var, e.g. APP_LOG_LEVEL=DEBUG
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="APP_", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
