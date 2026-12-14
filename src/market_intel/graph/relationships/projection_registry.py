from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
from datetime import datetime
import yaml

from src.market_intel.graph.relationships.relationship_registry import (
    RelationshipRegistry,
)
from database.scripts.event_db_creator import Event
from src.market_intel.utils.file_utils import get_yaml_file

@dataclass(frozen=True)
class RelationshipProjection:
    """
    A graph relationship derived from an event.

    source_entity_id and target_entity_id refer to existing
    canonical entities.
    """
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    projection_kind: str
    event_uid: str
    event_type: str
    event_date: datetime | None = None
    reporting_period: str | None = None
    event_status: str = "ongoing"
    event_attributes: list[dict[str, Any]] = field(default_factory=list)
    source_role: str = ""
    target_role: str = ""
    source_participant_relationship: str = ""
    target_participant_relationship: str = ""
    evidence: str = ""
    num_occurrences: int = 1


class ProjectionRegistryError(ValueError):
    """Raised when an event cannot be projected unambiguously."""


class ProjectionRegistry:
    """
    Converts event participants into entity-to-entity graph projections.
    """

    VALID_DIRECTIONS = {
        "entity_to_entity",
        "entity_to_event",
        "event_to_entity",
    }

    def __init__(self, relationship_registry: RelationshipRegistry, config_path: str):
        self.relationship_registry = relationship_registry
        self.config_path = config_path
        self.rules: dict[tuple[str, str], dict[str, Any]] = {}

        self._load()

    def _load(self) -> None:
        """it loads and validates projection rules from YAML."""

        try:
            config = get_yaml_file(self.config_path) or {}

        except yaml.YAMLError as exc:
            raise ProjectionRegistryError(
                f"Invalid YAML in {self.config_path}: {exc}"
            ) from exc

        if not isinstance(config, dict):
            raise ProjectionRegistryError(
                "Graph projection configuration must be a YAML mapping."
            )

        connection_rules = config.get("connection_rules")

        if not isinstance(connection_rules, list):
            raise ProjectionRegistryError(
                "'connection_rules' must be a list."
            )

        for index, rule in enumerate(connection_rules):
            self._register_rule(rule, index)

        print("yaml file loaded...")

    def _register_rule(self, rule: dict[str, Any], index: int) -> None:
        """it validates and registers one connection rule."""

        if not isinstance(rule, dict):
            raise ProjectionRegistryError(
                f"Connection rule at index {index} must be a mapping."
            )

        source_direction = rule.get("source_direction")
        target_direction = rule.get("target_direction")
        allowed = rule.get("allowed")
        derived_type_template = rule.get("derived_type_template")

        if source_direction not in self.VALID_DIRECTIONS:
            raise ProjectionRegistryError(
                f"Invalid source_direction in rule {index}: "
                f"{source_direction}"
            )

        if target_direction not in self.VALID_DIRECTIONS:
            raise ProjectionRegistryError(
                f"Invalid target_direction in rule {index}: "
                f"{target_direction}"
            )

        if not isinstance(allowed, bool):
            raise ProjectionRegistryError(
                f"'allowed' must be a boolean in rule {index}."
            )

        if allowed and (
            not isinstance(derived_type_template, str)
            or not derived_type_template.strip()
        ):
            raise ProjectionRegistryError(
                f"Allowed rule {index} must define a "
                "'derived_type_template'."
            )

        key = (source_direction, target_direction)

        if key in self.rules:
            raise ProjectionRegistryError(
                f"Duplicate projection rule: "
                f"{source_direction} -> {target_direction}"
            )

        self.rules[key] = rule


    def get_rule(
        self,
        source_direction: str,
        target_direction: str,
    ) -> dict[str, Any] | None:
        """
        Return the rule for a direction combination.
        Returns None when the combination is not configured.
        """

        return self.rules.get((source_direction, target_direction))

    def get_all_rules(self) -> list[dict[str, Any]]:
        """it returns all registered projection rules."""
        return list(self.rules.values())

    def is_allowed(
        self,
        source_direction: str,
        target_direction: str,
    ) -> bool:
        """Check whether a direction combination is permitted."""

        rule = self.get_rule(source_direction, target_direction)

        return rule is not None and rule["allowed"] is True

    def get_derived_relationship_type(
        self,
        source_direction: str,
        target_direction: str,
        source_relationship: str,
        target_relationship: str,
    ) -> str:
        """
        Generate the derived relationship type using the template
        configured for the given direction combination.
        """

        rule = self.get_rule(source_direction, target_direction)

        if rule is None:
            raise ProjectionRegistryError(
                f"No projection rule configured for "
                f"{source_direction} -> {target_direction}."
            )

        if not rule["allowed"]:
            raise ProjectionRegistryError(
                f"Projection is not allowed for "
                f"{source_direction} -> {target_direction}."
            )

        template = rule["derived_type_template"]

        try:
            relationship_type = template.format(
                source_relationship=source_relationship,
                target_relationship=target_relationship,
            )
        except KeyError as exc:
            raise ProjectionRegistryError(
                f"Invalid derived relationship template: {template}"
            ) from exc

        if not relationship_type.strip():
            raise ProjectionRegistryError(
                "Generated relationship type cannot be empty."
            )

        return relationship_type.upper()



    def project_event(
        self,
        event: Event,
        entity_types: Mapping[str, str],
    ) -> list[RelationshipProjection]:
        """
        Generate graph relationship projections for one event.

        Args:
            event:
                Event dataclass or an object exposing:
                event_uid, event_type, participants.

            entity_types:
                Mapping of canonical entity ID to canonical entity type.
                Example:
                {
                    "23tv5d8756fd": "company",
                    "7d57354vd868": "stock",
                }

        Returns:
            A list of RelationshipProjection objects.
        """
        
        event_uid = self._required_string(event.event_uid, "event_uid")
        event_type = self._required_string(event.event_type, "event_type")

        participants = list(event.participants or [])

        if not participants:
            return []

        normalized_participants = self._normalize_participants(
            participants,
            entity_types,
        )

        # A single participant must produce a self-loop.
        if len(normalized_participants) == 1:
            return [
                self._project_single_participant(
                    event,
                    normalized_participants[0],
                )
            ]

        projections = []

        # Direct entity-to-entity relationships.
        projections.extend(
            self._project_direct_relationships(
                event,
                normalized_participants,
            )
        )

        projections = self._deduplicate(projections)
        # for prj in projections:
        #     prj.event_date = event_context["event_date"]
        #     prj.event_attributes = event_context["event_attributes"]
        #     prj.reporting_period = event_context["reporting_period"]
        #     prj.event_status = event_context["event_status"]
        #     prj.evidence = event_context["evidence"]
        #     prj.num_occurrences = event_context["num_occurrences"]

        return projections

    def _normalize_participants(
        self,
        participants: Sequence[Any],
        entity_types: Mapping[str, str],
    ) -> list[dict[str, str]]:
        """Validate and normalize event participants."""

        normalized = []

        for participant in participants:
            entity_id = self._get_value(participant, "entity_id")
            role = self._get_value(participant, "role")
            relationship = self._get_value(
                participant,
                "relationship",
            )

            entity_id = self._required_string(
                entity_id,
                "participant.entity_id",
            )

            role = self._required_string(
                role,
                f"participant role for {entity_id}",
            )

            relationship = self._required_string(
                relationship,
                f"participant relationship for {entity_id}",
            ).lower()

            entity_type = entity_types.get(entity_id)

            if entity_type is None:
                raise ProjectionRegistryError(
                    f"Entity type not found for participant " f"'{entity_id}'."
                )

            entity_type = self._required_string(
                entity_type,
                f"entity type for {entity_id}",
            ).lower()

            # Validate that the participant's relationship is valid
            # for its entity type.
            definition = self.relationship_registry.get(relationship)

            self.relationship_registry.validate_event_participant(
                relationship_type=relationship,
                entity_type=entity_type,
            )

            normalized.append(
                {
                    "entity_id": entity_id,
                    "entity_type": entity_type,
                    "role": role,
                    "relationship": relationship,
                    "direction": definition.direction,
                }
            )

        return normalized

    def _extract_event_context(
        self,
        event: Event,
    ) -> dict[str, Any]:

        return {
            "event_uid": event.event_uid,
            "event_type": event.event_type,
            "event_date": event.event_date,
            "reporting_period": event.reporting_period,
            "event_status": event.status,
            "event_attributes": [
                {
                    "attribute_type": attribute["attribute_type"],
                    "name": attribute["name"],
                    "value": attribute["value"],
                }
                for attribute in event.attributes
            ],
            "evidence": event.evidence,
            "num_occurrences": event.num_occurrences
        }

    def _project_single_participant(
        self,
        event: Event,
        participant: dict[str, str],
    ) -> RelationshipProjection:
        """
        Create a self-loop for a single-participant event.

        The original relationship is retained as a property value
        in the projection object.
        """
        event_context = self._extract_event_context(event=event)
        return RelationshipProjection(
            source_entity_id=participant["entity_id"],
            target_entity_id=participant["entity_id"],
            relationship_type=participant["relationship"].upper(),
            projection_kind="self_loop",
            event_uid=event_context["event_uid"],
            event_type=event_context["event_type"],
            event_date=event_context["event_date"],
            event_status=event_context["event_status"],
            event_attributes=event_context["event_attributes"],
            reporting_period=event_context["reporting_period"],
            evidence=event_context["evidence"],
            num_occurrences=event_context["num_occurrences"],
            source_role=participant["role"],
            target_role=participant["role"],
            source_participant_relationship=participant["relationship"],
            target_participant_relationship=participant["relationship"],
        )


    def _project_direct_relationships(
        self,
        event: Event,
        participants: list[dict[str, str]],
    ) -> list[RelationshipProjection]:
        """
        Project directed relationships between distinct entities.

        Supports all configured direction combinations:
            1. entity_to_entity -> entity_to_entity
            2. entity_to_event  -> event_to_entity
            3. entity_to_entity -> event_to_entity
            4. entity_to_event  -> entity_to_entity
            4. entity_to_event  -> entity_to_event

        Each unordered participant pair is evaluated only once to prevent
        duplicate reverse projections.
        """

        projections = []
        processed_pairs = set()

        for i, source in enumerate(participants):
            source_definition = self.relationship_registry.get(
                source["relationship"]
            )
            source_direction = source_definition.direction

            for target in participants[i + 1:]:
                # Do not connect a participant to itself.
                if target["entity_id"] == source["entity_id"]:
                    continue

                # Each participant pair is processed only once.
                pair_key = frozenset({
                    source["entity_id"],
                    target["entity_id"],
                })

                if pair_key in processed_pairs:
                    continue

                target_definition = self.relationship_registry.get(
                    target["relationship"]
                )
                target_direction = target_definition.direction

                # Check the configured direction combination.
                if not self.is_allowed(
                    source_direction=source_direction,
                    target_direction=target_direction,
                ):
                    # Check the reverse combination before discarding the pair.
                    if not self.is_allowed(
                        source_direction=target_direction,
                        target_direction=source_direction,
                    ):
                        continue

                    # Reverse the participant orientation so the configured
                    # source and target directions remain in their proper order.
                    source, target = target, source
                    source_definition, target_definition = (
                        target_definition,
                        source_definition,
                    )
                    source_direction, target_direction = (
                        target_direction,
                        source_direction,
                    )

                processed_pairs.add(pair_key)

                # Validate direct entity-to-entity relationships against
                # the actual source and target entity types.
                if source_direction == "entity_to_entity":
                    try:
                        self.relationship_registry.validate_entity_relationship(
                            relationship_type=source["relationship"],
                            source_entity_type=source["entity_type"],
                            target_entity_type=target["entity_type"],
                        )
                    except ValueError:
                        continue

                relationship_type = (
                    self.get_derived_relationship_type(
                        source_direction=source_direction,
                        target_direction=target_direction,
                        source_relationship=source["relationship"],
                        target_relationship=target["relationship"],
                    )
                )

                event_context = self._extract_event_context(event=event)
                projections.append(
                    RelationshipProjection(
                        source_entity_id=source["entity_id"],
                        target_entity_id=target["entity_id"],
                        relationship_type=relationship_type.upper(),
                        projection_kind="direct",
                        event_uid=event_context["event_uid"],
                        event_type=event_context["event_type"],
                        event_date=event_context["event_date"],
                        event_status=event_context["event_status"],
                        event_attributes=event_context["event_attributes"],
                        reporting_period=event_context["reporting_period"],
                        evidence=event_context["evidence"],
                        num_occurrences=event_context["num_occurrences"],
                        source_role=source["role"],
                        target_role=target["role"],
                        source_participant_relationship=source["relationship"],
                        target_participant_relationship=target["relationship"],
                    )
                )

        return projections


    @staticmethod
    def _deduplicate(
        projections: list[RelationshipProjection],
    ) -> list[RelationshipProjection]:
        """Remove duplicate projections without losing direction."""

        unique = {}
        result = []

        for projection in projections:
            key = (
                projection.event_uid,
                projection.source_entity_id,
                projection.target_entity_id,
                projection.relationship_type,
                projection.projection_kind,
                projection.source_participant_relationship,
                projection.target_participant_relationship,
            )

            if key in unique:
                continue

            unique[key] = True
            result.append(projection)

        return result

    @staticmethod
    def _get_value(obj: Any, key: str) -> Any:
        """Support both dataclass objects and dictionaries."""

        if isinstance(obj, dict):
            return obj.get(key)

        return getattr(obj, key, None)

    @staticmethod
    def _required_string(value: Any, field_name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ProjectionRegistryError(f"Missing or invalid value for '{field_name}'.")

        return value.strip()
