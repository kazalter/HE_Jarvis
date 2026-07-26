"""Shared validated data models."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from jarvis.safety.permissions import RiskLevel


class UserCommand(BaseModel):
    """Validated text received from an external input source."""

    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text", mode="before")
    @classmethod
    def normalize_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class AppDefinition(BaseModel):
    """Validated application alias and discovery configuration."""

    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=100)
    aliases: list[str] = Field(min_length=1)
    executable: str = Field(min_length=1)
    candidate_paths: list[str] = Field(default_factory=list)
    process_names: list[str] = Field(min_length=1)


class AppCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apps: dict[str, AppDefinition]


class TodoItem(BaseModel):
    """One validated todo record read from SQLite."""

    id: int
    title: str
    due_date: date | None = None
    created_at: datetime
    completed_at: datetime | None = None


class SafetyDecision(BaseModel):
    """Authorization result returned before a skill is executed."""

    allowed: bool
    risk_level: RiskLevel
    requires_confirmation: bool = False
    message: str = ""


class ChatMessage(BaseModel):
    """One provider-neutral chat message."""

    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class TokenUsage(BaseModel):
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class LLMResponse(BaseModel):
    content: str = Field(min_length=1)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    model: str = ""


class SkillDescriptor(BaseModel):
    name: str
    description: str
    parameters: dict[str, str] = Field(default_factory=dict)


class LLMRouteDecision(BaseModel):
    """Strict structure accepted from an LLM routing response."""

    model_config = ConfigDict(extra="forbid")

    action: Literal["use_skill", "chat"]
    skill: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    reply: str | None = None

    @field_validator("reply")
    @classmethod
    def validate_reply_length(cls, value: str | None) -> str | None:
        if value is not None and len(value) > 10_000:
            raise ValueError("LLM reply is too long")
        return value

    @model_validator(mode="after")
    def validate_action_fields(self) -> "LLMRouteDecision":
        if self.action == "use_skill" and not self.skill:
            raise ValueError("use_skill action requires skill")
        if self.action == "chat":
            if not (self.reply and self.reply.strip()):
                raise ValueError("chat action requires reply")
            if self.skill is not None or self.parameters:
                raise ValueError("chat action cannot select a skill")
        return self


class ConversationMessage(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class SpeechTranscription(BaseModel):
    """Validated speech-to-text output safe to send to the intent router."""

    text: str = Field(min_length=1, max_length=2000)
    language: str = ""
    language_probability: float = Field(default=0.0, ge=0.0, le=1.0)
    duration_seconds: float = Field(ge=0.0)
    average_log_probability: float | None = None


class DataAnalysisRequest(BaseModel):
    """Strict whitelist of operations accepted by DataSkill."""

    model_config = ConfigDict(extra="forbid")

    operation: Literal["fields", "missing", "describe", "aggregate", "chart"]
    file_path: str = Field(min_length=1, max_length=1000)
    group_by: str | None = Field(default=None, min_length=1, max_length=200)
    value_column: str | None = Field(default=None, min_length=1, max_length=200)
    aggregation: Literal["sum", "mean", "count", "min", "max", "median"] = "mean"
    chart_type: Literal["bar", "line", "histogram"] = "bar"

    @field_validator("file_path", "group_by", "value_column", mode="before")
    @classmethod
    def strip_data_parameter(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_operation_parameters(self) -> "DataAnalysisRequest":
        if self.operation == "aggregate" and not (
            self.group_by and self.value_column
        ):
            raise ValueError("aggregate requires group_by and value_column")
        if self.operation == "chart":
            if not self.value_column:
                raise ValueError("chart requires value_column")
            if self.chart_type in {"bar", "line"} and not self.group_by:
                raise ValueError("bar and line charts require group_by")
        return self


class SkillResult(BaseModel):
    """Standard result returned by every skill."""

    success: bool
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    requires_confirmation: bool = False


class SkillMatch(BaseModel):
    """A skill's confidence and extracted parameters for one input."""

    skill_name: str
    confidence: float = Field(ge=0.0, le=1.0)
    extracted_parameters: dict[str, Any] = Field(default_factory=dict)


class RouteResult(BaseModel):
    """Validated result produced by local or LLM intent routing."""

    status: Literal[
        "matched", "confirmation_required", "unmatched", "invalid", "chat", "error"
    ]
    user_input: str
    skill_name: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    parameters: dict[str, Any] = Field(default_factory=dict)
    message: str = ""
    reply: str | None = None
    source: Literal["local", "llm"] = "local"
    requires_confirmation: bool = False
    llm_called: bool = False
    token_usage: TokenUsage = Field(default_factory=TokenUsage)
