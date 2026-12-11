"""Application settings loaded from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_LLM_MODEL = "deepseek/deepseek-v4.1-flash:free"
DEFAULT_LLM_BASE_URL = "https://api.sandbase.ai/v1"


class Settings(BaseSettings):
    """Typed application settings for the CAD & Engineering Drawing Analyzer backend."""

    model_config = SettingsConfigDict(
        env_file=(str(DEFAULT_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    database_url: str = Field(default="", alias="DATABASE_URL")
    storage_root: str = Field(default="./storage", alias="STORAGE_ROOT")
    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")
    default_user_identity: str = Field(
        default="local-engineer", alias="DEFAULT_USER_IDENTITY"
    )
    floorplancad_subset_limit: int = Field(
        default=50, ge=1, le=500, alias="FLOORPLANCAD_SUBSET_LIMIT"
    )
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default=DEFAULT_GEMINI_MODEL, alias="GEMINI_MODEL")
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_model: str = Field(default=DEFAULT_LLM_MODEL, alias="DEEPSEEK_MODEL")
    deepseek_base_url: str = Field(
        default=DEFAULT_LLM_BASE_URL, alias="DEEPSEEK_BASE_URL"
    )
    llm_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0, alias="LLM_TIMEOUT_SECONDS")
    llm_max_retries: int = Field(default=3, ge=0, le=10, alias="LLM_MAX_RETRIES")
    tesseract_cmd: str = Field(default="", alias="TESSERACT_CMD")
    gemini_timeout_seconds: float = Field(
        default=60.0, ge=5.0, le=300.0, alias="GEMINI_TIMEOUT_SECONDS"
    )
    gemini_max_retries: int = Field(default=3, ge=0, le=10, alias="GEMINI_MAX_RETRIES")

    @property
    def gemini_configured(self) -> bool:
        """Return True when a non-empty Gemini API key is configured."""
        return bool(self.gemini_api_key.strip())

    @property
    def deepseek_configured(self) -> bool:
        return bool(self.deepseek_api_key.strip())

    @property
    def llm_configured(self) -> bool:
        return self.deepseek_configured or self.gemini_configured

    @property
    def llm_model(self) -> str:
        if self.deepseek_configured:
            return self.deepseek_model.strip() or DEFAULT_LLM_MODEL
        return self.gemini_model

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def storage_root_path(self) -> Path:
        """Resolve storage root path relative to the repository root when relative."""
        path = Path(self.storage_root)
        if not path.is_absolute():
            return (REPO_ROOT / path).resolve()
        return path.resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
