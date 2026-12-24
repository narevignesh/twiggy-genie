"""Application configuration loaded from environment variables."""

from functools import lru_cache
import json
from pathlib import Path
from typing import Annotated, List, Optional

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

_ENV_CANDIDATES = (
    BACKEND_DIR / ".env",
    PROJECT_ROOT / ".env",
)

_MIN_PROD_JWT_BYTES = 32
_VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


def _resolve_env_file() -> Optional[str]:
    """Return the first existing .env file path without exposing its contents."""
    for candidate in _ENV_CANDIDATES:
        if candidate.is_file():
            return str(candidate)
    return None


def _parse_string_list(value: object, field_name: str) -> List[str]:
    """Parse JSON array strings, comma-separated strings, or lists into cleaned strings."""
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return []
        if stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except ValueError as exc:
                raise ValueError(f"{field_name} contains invalid JSON list syntax.") from exc
            if not isinstance(parsed, list):
                raise ValueError(f"{field_name} JSON value must be an array of strings.")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in stripped.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    raise ValueError(f"{field_name} must be a comma-separated string, JSON array, or list.")


class Settings(BaseSettings):
    """Runtime settings for Twiggy Genie backend, MCP server, and AI agent."""

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Twiggy Genie"
    app_env: str = Field(default="development", alias="APP_ENV")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, ge=1, le=65535, alias="PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    public_base_url: str = Field(default="http://localhost:8000", alias="PUBLIC_BASE_URL")

    mongodb_uri: Optional[SecretStr] = Field(default=None, alias="MONGODB_URI")
    mongodb_database: str = Field(default="twiggy_genie", alias="MONGODB_DATABASE")

    gemini_api_key: Optional[SecretStr] = Field(default=None, alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")

    jwt_secret: Optional[SecretStr] = Field(default=None, alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=1440, ge=1, alias="JWT_EXPIRE_MINUTES")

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
    mcp_allowed_hosts: Annotated[List[str], NoDecode] = Field(
        default_factory=list, alias="MCP_ALLOWED_HOSTS"
    )
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        alias="CORS_ORIGINS",
    )
    agent_max_tool_iterations: int = Field(
        default=8, ge=1, le=20, alias="AGENT_MAX_TOOL_ITERATIONS"
    )

    @field_validator("log_level", mode="before")
    @classmethod
    def validate_log_level(cls, value: object) -> str:
        normalized = str(value or "INFO").strip().upper()
        if normalized not in _VALID_LOG_LEVELS:
            raise ValueError(
                f"LOG_LEVEL must be one of {sorted(_VALID_LOG_LEVELS)}."
            )
        return normalized

    @field_validator("public_base_url", mode="before")
    @classmethod
    def validate_public_base_url(cls, value: object) -> str:
        cleaned = str(value or "http://localhost:8000").strip().rstrip("/")
        if not cleaned:
            return "http://localhost:8000"
        return cleaned

    @field_validator("mcp_allowed_hosts", mode="before")
    @classmethod
    def validate_mcp_allowed_hosts(cls, value: object) -> List[str]:
        return _parse_string_list(value, "MCP_ALLOWED_HOSTS")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def validate_cors_origins(cls, value: object) -> List[str]:
        raw_items = _parse_string_list(value, "CORS_ORIGINS")
        cleaned = [item.rstrip("/") for item in raw_items if item.rstrip("/")]
        if "*" in cleaned:
            raise ValueError(
                "CORS_ORIGINS cannot contain wildcard '*' when allow_credentials=True."
            )
        return cleaned

    def is_production(self) -> bool:
        """Return True when APP_ENV targets production."""
        return self.app_env.strip().lower() == "production"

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
        if self.is_production() and len(raw.encode("utf-8")) < _MIN_PROD_JWT_BYTES:
            raise RuntimeError(
                f"JWT_SECRET must be at least {_MIN_PROD_JWT_BYTES} bytes in production."
            )
        return raw

    def validate_production_readiness(self) -> List[str]:
        """Validate critical production configuration without revealing secret values."""
        errors: List[str] = []
        if not self.is_mongodb_configured():
            errors.append("MONGODB_URI must be configured with a real MongoDB Atlas URI.")
        try:
            self.get_jwt_secret()
        except RuntimeError as exc:
            errors.append(str(exc))
        if not self.cors_origins:
            errors.append("CORS_ORIGINS must include at least one allowed frontend origin.")
        return errors


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
