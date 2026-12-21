"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

_ENV_CANDIDATES = (
    BACKEND_DIR / ".env",
    PROJECT_ROOT / ".env",
)


def _resolve_env_file() -> Optional[str]:
    """Return the first existing .env file path without exposing its contents."""
    for candidate in _ENV_CANDIDATES:
        if candidate.is_file():
            return str(candidate)
    return None


class Settings(BaseSettings):
    """Runtime settings for Twiggy Genie Phase 1."""

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Twiggy Genie"
    app_env: str = Field(default="development", alias="APP_ENV")

    mongodb_uri: Optional[SecretStr] = Field(default=None, alias="MONGODB_URI")
    mongodb_database: str = Field(default="twiggy_genie", alias="MONGODB_DATABASE")

    gemini_api_key: Optional[SecretStr] = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")

    jwt_secret: Optional[SecretStr] = Field(default=None, alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=1440, alias="JWT_EXPIRE_MINUTES")

    currency: str = Field(default="INR", alias="APP_CURRENCY")
    delivery_fee_inr: float = Field(default=30.0, ge=0.0, alias="DELIVERY_FEE_INR")
    free_delivery_threshold_inr: Optional[float] = Field(
        default=500.0, ge=0.0, alias="FREE_DELIVERY_THRESHOLD_INR"
    )
    max_cart_item_quantity: int = Field(
        default=50, ge=1, le=500, alias="MAX_CART_ITEM_QUANTITY"
    )
    order_confirmation_ttl_minutes: int = Field(
        default=10, ge=1, le=1440, alias="ORDER_CONFIRMATION_TTL_MINUTES"
    )
    high_value_confirmation_threshold_inr: float = Field(
        default=2000.0, ge=0.0, alias="HIGH_VALUE_CONFIRMATION_THRESHOLD_INR"
    )
    mcp_allowed_hosts: List[str] = Field(
        default_factory=list, alias="MCP_ALLOWED_HOSTS"
    )
    cors_origins: List[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        alias="CORS_ORIGINS",
    )
    agent_max_tool_iterations: int = Field(
        default=8, ge=1, le=20, alias="AGENT_MAX_TOOL_ITERATIONS"
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def validate_cors_origins(cls, value: object) -> List[str]:
        if isinstance(value, str):
            raw_items = [item.strip() for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            raw_items = [str(item).strip() for item in value if str(item).strip()]
        else:
            raise ValueError("CORS_ORIGINS must be a comma-separated string or list.")

        cleaned = [item.rstrip("/") for item in raw_items]
        if "*" in cleaned:
            raise ValueError(
                "CORS_ORIGINS cannot contain wildcard '*' when allow_credentials=True."
            )
        return cleaned

    def is_mongodb_configured(self) -> bool:
        """Check whether a non-placeholder MongoDB URI is configured."""
        if self.mongodb_uri is None:
            return False
        raw = self.mongodb_uri.get_secret_value().strip()
        if not raw:
            return False
        return "USERNAME:PASSWORD@" not in raw and "cluster0.xxxxx.mongodb.net" not in raw

    def is_gemini_configured(self) -> bool:
        """Check whether a non-placeholder Gemini API key is configured."""
        if self.gemini_api_key is None:
            return False
        raw = self.gemini_api_key.get_secret_value().strip()
        if not raw:
            return False
        return raw != "your_new_gemini_api_key"

    def get_jwt_secret(self) -> str:
        """Return validated JWT secret without exposing it."""
        if self.jwt_secret is None:
            raise RuntimeError("JWT_SECRET is not configured.")
        raw = self.jwt_secret.get_secret_value().strip()
        if not raw or raw == "replace_with_a_secure_random_secret":
            raise RuntimeError(
                "JWT_SECRET must be set to a secure non-placeholder value."
            )
        return raw


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
