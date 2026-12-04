"""Validated local configuration with no side effects or secret diagnostics."""

from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Foundation settings; future capabilities extend this explicit contract."""

    model_config = SettingsConfigDict(
        env_prefix="ADVISOR_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )

    data_dir: Path = Path("data/local")
    database_path: Path = Path("database/advisor.db")
    export_dir: Path = Path("exports")
    hosted_enabled: bool = False
    ollama_endpoint: str = "http://127.0.0.1:11434"
    ollama_model: (
        Annotated[str, Field(max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")] | None
    ) = None
    review_context_tokens: Annotated[int, Field(strict=True, ge=4096, le=32768)] = 8192
    review_output_tokens: Annotated[int, Field(strict=True, ge=1, le=1000)] = 1000
    review_timeout_seconds: Annotated[int, Field(strict=True, ge=1, le=60)] = 45

    explanation_context_tokens: Annotated[int, Field(strict=True, ge=4096, le=32768)] = 12288
    explanation_output_tokens: Annotated[int, Field(strict=True, ge=1, le=1500)] = 1500
    explanation_timeout_seconds: Annotated[int, Field(strict=True, ge=1, le=60)] = 60

    intake_context_tokens: Annotated[int, Field(strict=True, ge=4096, le=32768)] = 8192
    intake_output_tokens: Annotated[int, Field(strict=True, ge=1, le=600)] = 600
    intake_timeout_seconds: Annotated[int, Field(strict=True, ge=1, le=60)] = 45

    @field_validator(
        "intake_context_tokens",
        "intake_output_tokens",
        "intake_timeout_seconds",
        "review_context_tokens",
        "review_output_tokens",
        "review_timeout_seconds",
        "explanation_context_tokens",
        "explanation_output_tokens",
        "explanation_timeout_seconds",
        mode="before",
    )
    @classmethod
    def environment_integer(cls, value: object) -> object:
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            return int(value)
        return value

    @field_validator("ollama_endpoint")
    @classmethod
    def local_endpoint(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Use an HTTP loopback Ollama origin without credentials or paths.")
        _ = parsed.port
        return value.rstrip("/")

    @field_validator("data_dir", "database_path", "export_dir", mode="before")
    @classmethod
    def reject_blank_path(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            raise ValueError("Configure a non-empty local path.")
        return value

    @field_validator("hosted_enabled")
    @classmethod
    def require_local_inference(cls, enabled: bool) -> bool:
        if enabled:
            raise ValueError("Hosted inference is not implemented in the development foundation.")
        return enabled
