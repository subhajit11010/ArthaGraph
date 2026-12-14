"""
This file is responsible for mapping the entities with the node labels for the graph to be built in Neo4J
"""


import json
from typing import Any, Iterable
from collections import defaultdict


from .label_registry import EntityLabelRegistry


from database.scripts.entity_db_creator import Entity

class EntityLabelMapper:
    def __init__(self):
        self.entity_label_reg = EntityLabelRegistry()

    def _to_properties(self, entity: Any) -> dict:
        """Convert an Entity object into Neo4j-compatible properties."""

        entity_uid = getattr(entity, "entity_uid", None)
        entity_name = getattr(entity, "entity_name", None)
        entity_type = getattr(entity, "entity_type", None)

        if not entity_uid:
            raise ValueError("Entity is missing entity_uid")

        if not entity_name:
            raise ValueError(
                f"Entity {entity_uid} is missing entity_name"
            )

        if not entity_type:
            raise ValueError(
                f"Entity {entity_uid} is missing entity_type"
            )

        aliases = getattr(entity, "aliases", []) or []
        listings = getattr(entity, "listings", []) or []

        # Neo4j supports lists of primitive values, but not lists of dictionaries.
        # Therefore, listings are stored as JSON for now.
        listings_json = json.dumps(
            listings,
            ensure_ascii=False,
            default=str
        )

        return {
            "entity_uid": str(entity_uid),
            "entity_name": str(entity_name).strip(),
            "entity_type": str(entity_type).strip().lower(),
            "aliases": [
                str(alias).strip()
                for alias in aliases
                if alias
            ],
            "listings_json": listings_json,
            "country": getattr(entity, "country", None),
            "description": getattr(entity, "description", None),
            "status": getattr(entity, "status", "active"),
        }

    async def upsert_entity(self, session: Any, entity: Any) -> None:
        """
        Create or update one entity node.

        The category label comes from the allowlisted label registry.
        """
        properties = self._to_properties(entity)

        label = self.entity_label_reg.get_neo4j_label(properties["entity_type"])

        query = f"""
        MERGE (e:Entity {{entity_uid: $entity_uid}})
        SET e:{label}
        SET e += $properties
        RETURN e.entity_uid AS entity_uid
        """

        await session.run(
            query,
            entity_uid=properties["entity_uid"],
            properties=properties
        )

    async def upsert_entities(
        self,
        session: Any,
        entities: Iterable[Any]
    ) -> int:
        """
        Batch upsert entities.

        Entities are grouped by Neo4j category label so each category
        can be inserted using one UNWIND query.

        Returns the number of entities processed.
        """

        grouped_entities = defaultdict(list)

        for entity in entities:
            properties = self._to_properties(entity)
            label = self.entity_label_reg.get_neo4j_label(properties["entity_type"])

            grouped_entities[label].append(properties)

        total_processed = 0

        for label, properties_list in grouped_entities.items():

            query = f"""
            UNWIND $entities AS row

            MERGE (e:Entity {{entity_uid: row.entity_uid}})
            SET e:{label}
            SET e += row

            RETURN count(e) AS processed
            """

            result = await session.run(
                query,
                entities=properties_list
            )

            await result.consume()

            total_processed += len(properties_list)

        return total_processed