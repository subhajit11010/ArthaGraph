import json
import re
from collections import defaultdict
from typing import Any
from neo4j import AsyncDriver

from .projection_registry import RelationshipProjection


class RelationshipMappingError(Exception):
    """Raised when relationship mapping or persistence fails."""
    pass


class RelationshipMapper:
    """
    Persists RelationshipProjection objects as relationships
    between existing Entity nodes in Neo4j.

    Each relationship is uniquely identified by:
        source_entity_id
        target_entity_id
        event_uid

    This preserves separate event provenance even when multiple
    events produce relationships between the same entities.
    """

    RELATIONSHIP_TYPE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]*$")

    def __init__(
        self,
        driver: AsyncDriver,
        database: str | None = None,
        batch_size: int = 500,
    ):
        self.driver = driver
        self.database = database
        self.batch_size = batch_size

        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero.")

 

    def _validate_projection(
        self,
        projection: RelationshipProjection,
    ) -> None:
        """Validate the fields required to persist a projection."""

        required_fields = {
            "source_entity_id": projection.source_entity_id,
            "target_entity_id": projection.target_entity_id,
            "relationship_type": projection.relationship_type,
            "event_uid": projection.event_uid,
        }

        for field_name, value in required_fields.items():
            if not isinstance(value, str) or not value.strip():
                raise RelationshipMappingError(
                    f"Invalid '{field_name}' in relationship projection."
                )

        # if projection.source_entity_id == projection.target_entity_id:
        #     raise RelationshipMappingError(
        #         "RelationshipMapper only accepts relationships "
        #         "between distinct entities."
        #     )

        relationship_type = projection.relationship_type.upper()

        if not self.RELATIONSHIP_TYPE_PATTERN.fullmatch(relationship_type):
            raise RelationshipMappingError(
                f"Invalid Neo4j relationship type: {relationship_type}"
            )

        if not isinstance(projection.event_attributes, list):
            raise RelationshipMappingError("event_attributes must be a list.")

        for attribute in projection.event_attributes:
            if not isinstance(attribute, dict):
                raise RelationshipMappingError(
                    "Every event attribute must be a dictionary."
                )

            if not all(key in attribute for key in ("attribute_type", "name", "value")):
                raise RelationshipMappingError(
                    f"Malformed event attribute: {attribute}"
                )


    def _serialize_projection(
        self,
        projection: RelationshipProjection,
    ) -> dict[str, Any]:
        """
        Convert a RelationshipProjection into Neo4j-compatible
        relationship properties.
        """

        self._validate_projection(projection)

        event_attributes = json.dumps(
            projection.event_attributes,
            ensure_ascii=False,
            default=str,
        )

        return {
            "source_entity_id": projection.source_entity_id,
            "target_entity_id": projection.target_entity_id,
            "event_uid": projection.event_uid,
            "event_type": projection.event_type,
            "event_date": projection.event_date,
            "reporting_period": projection.reporting_period,
            "event_status": projection.event_status,
            "event_attributes": event_attributes,
            "evidence": projection.evidence,
            "projection_kind": projection.projection_kind,
            "num_occurrences": projection.num_occurrences,
            "source_role": projection.source_role,
            "target_role": projection.target_role,
            "source_participant_relationship": (
                projection.source_participant_relationship
            ),
            "target_participant_relationship": (
                projection.target_participant_relationship
            ),
        }


    def _group_projections(
        self,
        projections: list[RelationshipProjection],
    ) -> dict[str, list[dict[str, Any]]]:
        """
        Group serialized projections by Neo4j relationship type.

        Relationship types cannot be passed as Cypher parameters,
        so they are validated and interpolated into the query.
        """

        grouped = defaultdict(list)

        for projection in projections:
            relationship_type = projection.relationship_type.upper()

            grouped[relationship_type].append(self._serialize_projection(projection))

        return dict(grouped)

    # ---------------------------------------------------------
    # NEO4J PERSISTENCE
    # ---------------------------------------------------------

    async def _create_relationship_batch(
        self,
        tx,
        relationship_type: str,
        rows: list[dict[str, Any]],
    ) -> int:
        """
        Create or update a batch of relationships of one type.

        Existing relationships for the same endpoints and event_uid
        are updated rather than duplicated.
        """

        if not self.RELATIONSHIP_TYPE_PATTERN.fullmatch(relationship_type):
            raise RelationshipMappingError(
                f"Unsafe relationship type: {relationship_type}"
            )

        query = f"""
        UNWIND $rows AS row

        MATCH (source:Entity {{entity_uid: row.source_entity_id}})
        MATCH (target:Entity {{entity_uid: row.target_entity_id}})

        MERGE (
            source
        )-[relationship:{relationship_type} {{
            event_uid: row.event_uid
        }}]->(
            target
        )

        SET relationship += row

        RETURN count(relationship) AS processed
        """

        result = await tx.run(query, rows=rows)
        record = await result.single()

        processed = record["processed"] if record else 0

        if processed != len(rows):
            raise RelationshipMappingError(
                f"Only {processed} of {len(rows)} projections "
                f"were matched for relationship type "
                f"'{relationship_type}'. One or more entity nodes "
                "may be missing."
            )

        return processed

    async def _write_transaction(
        self,
        tx,
        grouped_projections: dict[str, list[dict[str, Any]]],
    ) -> int:
        """
        Persist all grouped projections in one Neo4j transaction.

        If a batch fails, the transaction is rolled back.
        """

        total_processed = 0

        for relationship_type, rows in grouped_projections.items():

            for start in range(0, len(rows), self.batch_size):
                batch = rows[start : start + self.batch_size]

                processed = await self._create_relationship_batch(
                    tx=tx,
                    relationship_type=relationship_type,
                    rows=batch,
                )

                total_processed += processed

        return total_processed

    # ---------------------------------------------------------
    # PUBLIC API
    # ---------------------------------------------------------

    async def create_relationships(
        self,
        projections: list[RelationshipProjection],
    ) -> dict[str, Any]:
        """
        Persist a list of RelationshipProjection objects.

        Returns basic insertion statistics.
        """

        if not projections:
            return {
                "total": 0,
                "processed": 0,
                "relationship_types": {},
            }

        grouped_projections = self._group_projections(projections)

        total = len(projections)

        try:
            async with self.driver.session(database=self.database) as session:

                processed = await session.execute_write(
                    self._write_transaction,
                    grouped_projections,
                )

        except Exception as exc:
            if isinstance(exc, RelationshipMappingError):
                raise

            raise RelationshipMappingError(
                f"Failed to persist graph relationships: {exc}"
            ) from exc

        return {
            "total": total,
            "processed": processed,
            "relationship_types": {
                relationship_type: len(rows)
                for relationship_type, rows in grouped_projections.items()
            },
        }
