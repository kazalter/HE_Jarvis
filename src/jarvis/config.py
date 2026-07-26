"""Application configuration loading and validation."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from jarvis.models import AppCatalog


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.yaml"


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = "Jarvis Desktop Agent"
    language: str = "zh-CN"
    debug: bool = False


class RouterSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    local_match_threshold: float = Field(default=0.8, ge=0.0, le=1.0)
    confirmation_threshold: float = Field(default=0.5, ge=0.0, le=1.0)
    allow_llm_fallback: bool = False

    @model_validator(mode="after")
    def validate_threshold_order(self) -> "RouterSettings":
        if self.confirmation_threshold > self.local_match_threshold:
            raise ValueError("confirmation_threshold 不能高于 local_match_threshold")
        return self


class LoggingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: str = "INFO"
    directory: Path = Path("data/logs")
    rotation: str = "10 MB"
    retention: str = "14 days"


class SafetySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    require_confirmation_for_high_risk: bool = True
    allow_shell_execution: bool = False
    allow_file_deletion: bool = False


class PathsSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_search_directories: list[str] = Field(
        default_factory=lambda: ["Desktop", "Downloads", "Documents"]
    )
    database: Path = Path("data/jarvis.db")
    app_aliases_file: Path = Path("config/app_aliases.yaml")


class WebSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_url: str = "https://www.google.com/search?q={query}"
    known_sites: dict[str, str] = Field(
        default_factory=lambda: {
            "github": "https://github.com",
            "必应": "https://www.bing.com",
        }
    )


class LLMSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: Literal["ollama", "openai_compatible"] = "ollama"
    model: str = Field(default="qwen3", min_length=1)
    base_url: str = "http://localhost:11434"
    api_key_env: str = "OPENAI_API_KEY"
    max_input_tokens: int = Field(default=2000, ge=256, le=32_000)
    max_output_tokens: int = Field(default=500, ge=64, le=8_000)
    history_turns: int = Field(default=2, ge=0, le=10)
    request_timeout_seconds: float = Field(default=60.0, ge=1.0, le=600.0)
    skill_confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("LLM base_url 必须是有效的 HTTP/HTTPS 地址")
        return value.rstrip("/")


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: AppSettings = Field(default_factory=AppSettings)
    router: RouterSettings = Field(default_factory=RouterSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)
    web: WebSettings = Field(default_factory=WebSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)


def _read_yaml(config_path: Path) -> dict[str, Any]:
    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在：{config_path}")

    try:
        raw_data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"配置文件 YAML 格式无效：{config_path}") from exc

    if raw_data is None:
        return {}
    if not isinstance(raw_data, dict):
        raise ValueError("配置文件顶层必须是对象")
    return raw_data


def _apply_environment_overrides(data: dict[str, Any]) -> dict[str, Any]:
    app = data.setdefault("app", {})
    router = data.setdefault("router", {})
    logging_config = data.setdefault("logging", {})
    llm = data.setdefault("llm", {})

    overrides: tuple[tuple[str, dict[str, Any], str], ...] = (
        ("JARVIS_DEBUG", app, "debug"),
        ("JARVIS_LOG_LEVEL", logging_config, "level"),
        ("JARVIS_LOCAL_MATCH_THRESHOLD", router, "local_match_threshold"),
        ("JARVIS_CONFIRMATION_THRESHOLD", router, "confirmation_threshold"),
        ("JARVIS_LLM_ENABLED", llm, "enabled"),
        ("JARVIS_LLM_PROVIDER", llm, "provider"),
        ("JARVIS_LLM_MODEL", llm, "model"),
        ("JARVIS_LLM_BASE_URL", llm, "base_url"),
    )
    for environment_name, section, key in overrides:
        value = os.getenv(environment_name)
        if value is not None:
            section[key] = value
    return data


def resolve_project_path(path: Path | str) -> Path:
    """Resolve a configured project-relative path."""

    resolved_path = Path(path).expanduser()
    if not resolved_path.is_absolute():
        resolved_path = PROJECT_ROOT / resolved_path
    return resolved_path.resolve()


def load_app_catalog(config_path: Path | str) -> AppCatalog:
    """Load and validate application aliases from a dedicated YAML file."""

    return AppCatalog.model_validate(_read_yaml(resolve_project_path(config_path)))


def load_settings(config_path: Path | str | None = None) -> Settings:
    """Load settings from YAML, then apply supported environment overrides."""

    load_dotenv(PROJECT_ROOT / ".env")
    selected_path = Path(
        config_path or os.getenv("JARVIS_CONFIG_FILE", DEFAULT_CONFIG_PATH)
    ).expanduser()
    if not selected_path.is_absolute():
        selected_path = PROJECT_ROOT / selected_path

    yaml_settings = Settings.model_validate(_read_yaml(selected_path.resolve()))
    data = _apply_environment_overrides(yaml_settings.model_dump(mode="python"))
    return Settings.model_validate(data)
