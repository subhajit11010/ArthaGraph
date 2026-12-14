from typing import Any, Iterable
from neo4j import AsyncDriver

from .connection import Neo4jConnection
from .entities.entity_label_mapper import EntityLabelMapper
from .relationships.projection_registry import ProjectionRegistry
from .relationships.relationship_mapper import RelationshipMapper
from database.scripts.entity_db_creator import Entity
from database.scripts.event_db_creator import Event

class GraphProjectionError(Exception):
    """Raised when graph projection or orchestration fails."""
    pass


class GraphProjector:
    """
    Coordinates entity and relationship projection into Neo4j.

    Entity resolution is performed externally. This class receives
    canonical entities and their corresponding event.
    """

    def __init__(
        self,
        connection: Neo4jConnection,
        entity_mapper: EntityLabelMapper,
        projection_registry: ProjectionRegistry,
        relationship_mapper: RelationshipMapper | None = None,
    ):
        self.connection = connection
        self.entity_mapper = entity_mapper
        self.projection_registry = projection_registry

        self.relationship_mapper = relationship_mapper or RelationshipMapper(
            driver=connection.driver,
            database=connection.database,
        )

    async def project_entities(self, entities: list[Entity]) -> int:
        """
        it will project all the entities into the graph.
        """
        entities = list(entities)
        if not entities:
            raise GraphProjectionError(
                f"No canonical entities supplied."
            )
        
        try:
            async with self.connection.session() as session:
                entity_count = await self.entity_mapper.upsert_entities(
                    session=session,
                    entities=entities,
                )
                return entity_count

        except Exception as exc:
            raise GraphProjectionError(
                f"Failed to project some entities: {exc}"
            ) from exc

    async def project_event(
        self,
        event: Event,
        entity_types_map: dict[str, str]
    ) -> dict[str, Any]:
        """
        Project one event and its canonical entities into Neo4j.

        Steps:
            1. Upsert entity nodes.
            2. Generate relationship projections.
            3. Persist graph relationships.
        """

        event_uid = event.event_uid

        try:
            projections = self.projection_registry.project_event(event, entity_types=entity_types_map)

            print("project_event function completed successfully..")

            if projections is None:
                raise GraphProjectionError(
                    f"ProjectionRegistry returned None for event "
                    f"'{event_uid}'. Expected a list of projections."
                )

            relationship_result = await self.relationship_mapper.create_relationships(
                projections=projections
            )

            return {
                "event_uid": event_uid,
                "status": "success",
                "relationships": relationship_result,
            }

        except Exception as exc:
            raise GraphProjectionError(
                f"Failed to project event '{event_uid}': {exc}"
            ) from exc



    async def project_entities_and_events(
        self,
        events: list[Event],
        entities: list[Entity],
        entity_types_map: dict[str, str]
    ) -> dict[str, Any]:
        """
        Project multiple events and entities.
        Events are processed sequentially.
        """

        results = []
        failures = []
        entities_processed = await self.project_entities(entities=entities)

        print("Project Entity Completed..")
        for event in events:
            event_uid = event.event_uid
            try:
                result = await self.project_event(
                    event=event,
                    entity_types_map=entity_types_map
                )

                results.append(result)

            except GraphProjectionError as exc:
                failures.append(
                    {
                        "event_uid": event_uid,
                        "error": str(exc),
                    }
                )

        return {
            "total_entities_processed": entities_processed,
            "total_events": len(results) + len(failures),
            "successful_events": len(results),
            "failed_events": len(failures),
            "results": results,
            "failures": failures,
        }
