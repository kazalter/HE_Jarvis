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
    def validate_threshold_order(self) -> RouterSettings:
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


class DesktopSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimize_to_tray: bool = True
    start_minimized: bool = False
    global_hotkey_enabled: bool = True
    global_hotkey: Literal["Ctrl+Alt+J"] = "Ctrl+Alt+J"


class DataSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    output_directory: Path = Path("data/outputs")
    max_file_size_mb: int = Field(default=50, ge=1, le=500)
    max_rows: int = Field(default=100_000, ge=1, le=1_000_000)
    max_columns: int = Field(default=200, ge=1, le=2000)
    max_group_results: int = Field(default=100, ge=1, le=1000)


class SpeechSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    whisper_model: str = Field(default="small", min_length=1)
    device: Literal["auto", "cpu", "cuda"] = "cpu"
    compute_type: str = "int8"
    language: str = "zh"
    beam_size: int = Field(default=5, ge=1, le=10)
    hotwords: list[str] = Field(
        default_factory=lambda: [
            "打开",
            "关闭",
            "查看",
            "搜索",
            "文件夹",
            "记事本",
            "浏览器",
            "Chrome",
            "VS Code",
            "待办",
        ]
    )
    vad_min_silence_ms: int = Field(default=300, ge=100, le=2000)
    sample_rate: int = Field(default=16_000, ge=8_000, le=48_000)
    channels: int = Field(default=1, ge=1, le=2)
    microphone_device: int | str | None = None
    min_recording_seconds: float = Field(default=0.3, ge=0.1, le=5.0)
    max_recording_seconds: float = Field(default=60.0, ge=1.0, le=300.0)
    min_language_probability: float = Field(default=0.3, ge=0.0, le=1.0)
    min_average_log_probability: float = Field(default=-1.2, ge=-5.0, le=0.0)
    model_directory: Path = Path("data/models/whisper")

    @model_validator(mode="after")
    def validate_recording_duration(self) -> SpeechSettings:
        if self.min_recording_seconds >= self.max_recording_seconds:
            raise ValueError("min_recording_seconds 必须小于 max_recording_seconds")
        return self


class TTSSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    provider: Literal["windows_sapi"] = "windows_sapi"
    rate: int = Field(default=0, ge=-10, le=10)
    volume: int = Field(default=100, ge=0, le=100)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    app: AppSettings = Field(default_factory=AppSettings)
    router: RouterSettings = Field(default_factory=RouterSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    paths: PathsSettings = Field(default_factory=PathsSettings)
    web: WebSettings = Field(default_factory=WebSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    desktop: DesktopSettings = Field(default_factory=DesktopSettings)
    data: DataSettings = Field(default_factory=DataSettings)
    speech: SpeechSettings = Field(default_factory=SpeechSettings)
    tts: TTSSettings = Field(default_factory=TTSSettings)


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
    speech = data.setdefault("speech", {})
    tts = data.setdefault("tts", {})

    overrides: tuple[tuple[str, dict[str, Any], str], ...] = (
        ("JARVIS_DEBUG", app, "debug"),
        ("JARVIS_LOG_LEVEL", logging_config, "level"),
        ("JARVIS_LOCAL_MATCH_THRESHOLD", router, "local_match_threshold"),
        ("JARVIS_CONFIRMATION_THRESHOLD", router, "confirmation_threshold"),
        ("JARVIS_LLM_ENABLED", llm, "enabled"),
        ("JARVIS_LLM_PROVIDER", llm, "provider"),
        ("JARVIS_LLM_MODEL", llm, "model"),
        ("JARVIS_LLM_BASE_URL", llm, "base_url"),
        ("JARVIS_SPEECH_ENABLED", speech, "enabled"),
        ("JARVIS_WHISPER_MODEL", speech, "whisper_model"),
        ("JARVIS_WHISPER_DEVICE", speech, "device"),
        ("JARVIS_WHISPER_COMPUTE_TYPE", speech, "compute_type"),
        ("JARVIS_TTS_ENABLED", tts, "enabled"),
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
