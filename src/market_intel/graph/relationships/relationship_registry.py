from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

from src.market_intel.utils.file_utils import get_yaml_file

@dataclass(frozen=True)
class RelationshipDefinition:
    """Normalized representation of a relationship from YAML."""

    relationship_type: str
    direction: str
    source_types: tuple[str, ...]
    target_types: tuple[str, ...]
    description: str


class RelationshipRegistry:
    """
    Loads and validates relationship definitions from relationship_types.yaml.

    Supported directions:
        - entity_to_event
        - event_to_entity
        - entity_to_entity

    This registry validates relationship semantics. It does not create
    Neo4j nodes or relationships.
    """

    VALID_DIRECTIONS = {
        "entity_to_event",
        "event_to_entity",
        "entity_to_entity",
    }

    # Maps alternate entity type names to canonical entity types.
    ENTITY_TYPE_ALIASES = {
        "government_agency_or_regulator": (
            "government_agency",
            "regulatory_body",
        )
    }

    def __init__(self, yaml_file_name: str):
        self.yaml_file_name = yaml_file_name

        self._relationships: dict[str, RelationshipDefinition] = {}
        self._fallback: Optional[dict] = None

        self.load()

    def load(self) -> None:
        """Load and validate the relationship YAML file."""

        data = get_yaml_file(filename=self.yaml_file_name)

        if not isinstance(data, dict):
            raise ValueError("Invalid relationship YAML: expected a mapping.")

        relationship_items = data.get("relationship_types")

        if not isinstance(relationship_items, list):
            raise ValueError(
                "Invalid relationship YAML: " "'relationship_types' must be a list."
            )

        relationships = {}

        for item in relationship_items:
            definition = self._parse_relationship(item)

            if definition.relationship_type in relationships:
                raise ValueError(
                    "Duplicate relationship type: " f"{definition.relationship_type}"
                )

            relationships[definition.relationship_type] = definition

        fallback = data.get("fallback")

        if fallback is not None:
            if not isinstance(fallback, dict):
                raise ValueError("Invalid fallback definition: expected a mapping.")

            fallback_type = fallback.get("type")

            if not isinstance(fallback_type, str) or not fallback_type.strip():
                raise ValueError("Fallback must have a non-empty relationship type.")

            fallback_type = fallback_type.strip().lower()

            if fallback_type in relationships:
                raise ValueError(
                    f"Fallback type '{fallback_type}' "
                    "is already defined as a regular relationship."
                )

            self._fallback = {
                "type": fallback_type,
                "description": str(fallback.get("description", "")).strip(),
            }

        self._relationships = relationships

    def _parse_relationship(self, item: dict) -> RelationshipDefinition:
        """Parse one relationship definition from YAML."""

        if not isinstance(item, dict):
            raise ValueError("Each relationship definition must be a mapping.")

        relationship_type = item.get("type")
        direction = item.get("direction")

        if not isinstance(relationship_type, str) or not relationship_type.strip():
            raise ValueError("Every relationship must have a non-empty 'type'.")

        relationship_type = relationship_type.strip().lower()

        if not isinstance(direction, str):
            raise ValueError(
                f"Missing direction for relationship '{relationship_type}'."
            )

        direction = direction.strip().lower()

        if direction not in self.VALID_DIRECTIONS:
            raise ValueError(
                f"Unsupported direction '{direction}' "
                f"for relationship '{relationship_type}'."
            )

        source_types = self._get_entity_types(
            item,
            plural_key="source_types",
            singular_key="source_type",
        )

        target_types = self._get_entity_types(
            item,
            plural_key="target_types",
            singular_key="target_type",
        )

        self._validate_direction_schema(
            relationship_type,
            direction,
            source_types,
            target_types,
        )

        return RelationshipDefinition(
            relationship_type=relationship_type,
            direction=direction,
            source_types=source_types,
            target_types=target_types,
            description=str(item.get("description", "")).strip(),
        )

    @staticmethod
    def _get_entity_types(
        item: dict,
        plural_key: str,
        singular_key: str,
    ) -> tuple[str, ...]:
        """it reads either a plural or singular entity type field."""

        values = item.get(plural_key)

        if values is None:
            single_value = item.get(singular_key)
            values = [single_value] if single_value is not None else []

        if isinstance(values, str):
            values = [values]

        if not isinstance(values, list):
            raise ValueError(f"'{plural_key}' must be a list of entity types.")

        normalized = []

        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Invalid entity type in '{plural_key}'.")

            normalized.append(value.strip().lower())

        return tuple(normalized)

    @staticmethod
    def _validate_direction_schema(
        relationship_type: str,
        direction: str,
        source_types: tuple[str, ...],
        target_types: tuple[str, ...],
    ) -> None:
        """it ensures the YAML fields match the declared direction."""

        if direction == "entity_to_event":
            if not source_types:
                raise ValueError(f"'{relationship_type}' requires source_types.")

            if "event" not in target_types:
                raise ValueError(f"'{relationship_type}' must target an event.")

        elif direction == "event_to_entity":
            if "event" not in source_types:
                raise ValueError(
                    f"'{relationship_type}' must have event as its source."
                )

            if not target_types:
                raise ValueError(f"'{relationship_type}' requires target_types.")

        elif direction == "entity_to_entity":
            if not source_types or not target_types:
                raise ValueError(
                    f"'{relationship_type}' requires both "
                    "source_types and target_types."
                )

            if "event" in source_types or "event" in target_types:
                raise ValueError(
                    f"'{relationship_type}' is entity_to_entity "
                    "and cannot use event as an endpoint."
                )


    @classmethod
    def normalize_entity_type(cls, entity_type: str) -> tuple[str, ...]:
        """
        Normalize an entity type to its canonical type or types.

        Examples:
            government_agency_or_regulator
                -> (government_agency, regulatory_body)

            stock_ticker
                -> (stock,)
        """

        if not isinstance(entity_type, str) or not entity_type.strip():
            raise ValueError("Entity type must be a non-empty string.")

        normalized = entity_type.strip().lower()

        aliases = cls.ENTITY_TYPE_ALIASES.get(normalized)

        if aliases is not None:
            return aliases

        return (normalized,)

    
    def get(self, relationship_type: str) -> RelationshipDefinition:
        """Retrieve a relationship definition by its type."""

        if not isinstance(relationship_type, str) or not relationship_type.strip():
            raise ValueError("Relationship type must be non-empty.")

        relationship_type = relationship_type.strip().lower()

        definition = self._relationships.get(relationship_type)

        if definition is None:
            raise KeyError(f"Unknown relationship type: {relationship_type}")

        return definition

    def get_all(self) -> list[RelationshipDefinition]:
        """Return all registered relationship definitions."""

        return list(self._relationships.values())

    def get_by_direction(
        self,
        direction: str,
    ) -> list[RelationshipDefinition]:
        """Return relationships belonging to a particular direction."""

        direction = direction.strip().lower()

        if direction not in self.VALID_DIRECTIONS:
            raise ValueError(f"Unsupported direction: {direction}")

        return [
            definition
            for definition in self._relationships.values()
            if definition.direction == direction
        ]

    def has(self, relationship_type: str) -> bool:
        """Check whether a regular relationship type exists."""

        if not isinstance(relationship_type, str):
            return False

        return relationship_type.strip().lower() in self._relationships

  
    def validate_event_participant(
        self,
        relationship_type: str,
        entity_type: str,
    ) -> RelationshipDefinition:
        """
        Validate a participant's relationship with an event.
        """

        definition = self.get(relationship_type)

        if definition.direction == "entity_to_event":
            allowed_types = definition.source_types

        elif definition.direction == "event_to_entity":
            allowed_types = definition.target_types

        else:
            allowed_types = definition.source_types + definition.target_types

        actual_types = set(self.normalize_entity_type(entity_type))
        allowed_canonical_types = set()

        for allowed_type in allowed_types:
            allowed_canonical_types.update(self.normalize_entity_type(allowed_type))

        if not actual_types.intersection(allowed_canonical_types):
            raise ValueError(
                f"Entity type '{entity_type}' is not permitted for "
                f"relationship '{relationship_type}'. "
                f"Allowed types: {sorted(allowed_canonical_types)}"
            )

        return definition

    def validate_entity_relationship(
        self,
        relationship_type: str,
        source_entity_type: str,
        target_entity_type: str,
    ) -> RelationshipDefinition:
        """
        Validate a direct entity-to-entity relationship.

        The source and target order is significant.
        """

        definition = self.get(relationship_type)

        if definition.direction != "entity_to_entity":
            raise ValueError(
                f"'{relationship_type}' is not an entity_to_entity " "relationship."
            )

        actual_source_types = set(self.normalize_entity_type(source_entity_type))

        actual_target_types = set(self.normalize_entity_type(target_entity_type))

        allowed_source_types = set()
        allowed_target_types = set()

        for entity_type in definition.source_types:
            allowed_source_types.update(self.normalize_entity_type(entity_type))

        for entity_type in definition.target_types:
            allowed_target_types.update(self.normalize_entity_type(entity_type))

        if not actual_source_types.intersection(allowed_source_types):
            raise ValueError(
                f"Source entity type '{source_entity_type}' is not "
                f"permitted for '{relationship_type}'."
            )

        if not actual_target_types.intersection(allowed_target_types):
            raise ValueError(
                f"Target entity type '{target_entity_type}' is not "
                f"permitted for '{relationship_type}'."
            )

        return definition

   

    def get_fallback(self, explicitly_stated: bool = False) -> dict:
        """
        Return the unclassified fallback definition.

        It is available only for an explicitly stated relationship
        that cannot be represented by an existing relationship type.

        It must never be used for an inferred relationship.
        """

        if not explicitly_stated:
            raise ValueError(
                "The unclassified fallback can only be used for "
                "explicitly stated relationships."
            )

        if self._fallback is None:
            raise RuntimeError("No fallback relationship is defined in the YAML.")

        return self._fallback

    

    def __len__(self) -> int:
        return len(self._relationships)

    def __contains__(self, relationship_type: str) -> bool:
        return self.has(relationship_type)

    def __repr__(self) -> str:
        return (
            f"RelationshipRegistry("
            f"relationships={len(self._relationships)}, "
            f"yaml_path='{self.yaml_file_name}')"
        )
