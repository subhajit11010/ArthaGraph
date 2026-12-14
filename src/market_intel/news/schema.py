from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


SourceType = Literal[
    "news_article",
    "exchange_announcement",
    "broker_report",
    "social_post",
]


class IngestedItem(BaseModel):
    """Canonical schema for records entering the market intelligence pipeline."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )

    # Schema and internal identity
    schema_version: int = 1
    record_id: str = Field(
        default_factory=lambda: str(uuid4())
    )

    # Source information
    source: str
    source_type: SourceType

    # Common content fields
    title: str | None = None
    content: str | None = None
    author: str | None = None
    url: str | None = None
    language: str | None = None

    # Timestamps must be timezone-aware
    published_at: datetime | None = None
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # Preserve source-specific fields
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("source cannot be empty")
        return value

    @field_validator("title", "content", "url", "language")
    @classmethod
    def normalize_optional_strings(
        cls, value: str | None
    ) -> str | None:
        if value is None:
            return None

        value = value.strip()
        return value or None

    @field_validator("published_at", "received_at")
    @classmethod
    def ensure_timezone_aware(
        cls, value: datetime | None
    ) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Timestamp must include timezone information")
        return value

    @field_validator("schema_version")
    @classmethod
    def validate_schema_version(cls, value: int) -> int:
        if value != 1:
            raise ValueError("Unsupported schema version")
        return value


class NormalizedItem(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )

    schema_version: int = 1
    record_id: str
    source: str | None = None
    source_type: SourceType

    title: str | None = None
    content: str | None = None
    author: str | None = None
    content_hash: str | None = None
    url: str | None = None
    language: str | None = None

    published_at: datetime
    received_at: datetime
    metadata: dict[str, Any]