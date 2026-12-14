from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import datetime, timezone
from typing import Any, Literal


class _Strict(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        str_strip_whitespace=True,
    )

class RawEntitySchema(_Strict):
    entity_id: str = Field(min_length=1)
    mention: str = Field(min_length=1)
    canonical_name: str | None = None
    entity_type: str = Field(min_length=1)
    ticker: str | None = None
    exchange: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    evidence: str = Field(min_length=1)


class RawParticipantSchema(_Strict):
    entity_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    relationship: str = Field(min_length=1)


class RawAttributeSchema(_Strict):
    attribute_type: str = Field(min_length=1)
    name: str = Field(min_length=1)
    value: str  # value as written in the article, incl. currency/units


class RawEventSchema(_Strict):
    event_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    description: str = Field(min_length=1)

    # No default => listed under "required" in the JSON schema, so the model cannot skip them.
    # min_length=1 on participants => at least one participant must be emitted.
    participants: list[RawParticipantSchema] = Field(min_length=1)
    attributes: list[RawAttributeSchema]  # required, but may be []
    event_date: datetime | None = None
    reporting_period: str | None = None

    status: Literal["past", "ongoing", "future", "unknown"]
    evidence: str = Field(min_length=1)


class ExtractionResult(BaseModel):
    entities: list[RawEntitySchema]
    events: list[RawEventSchema]


# class BaseNLP(BaseModel):
#     model_config = ConfigDict(
#         extra="forbid"
#     )

#     schema_version: int = 1
#     record_id: str

#     entities: list[EntitySchema]
#     events: list[EventSchema]




# class EntityResolutionSchema(BaseModel):
#     model_config = ConfigDict(extra="forbid")

#     entity_id: str

#     resolution_status: Literal[
#         "matched",
#         "new_entity",
#         "ambiguous",
#         "unresolved"
#     ]

#     match_method: Literal[
#         "ticker",
#         "isin",
#         "cik",
#         "lei",
#         "canonical_name",
#         "alias",
#         "fuzzy_match",
#         "none"
#     ] = "none"

#     confidence: float | None = None