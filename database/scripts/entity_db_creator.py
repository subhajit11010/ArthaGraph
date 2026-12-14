from __future__ import annotations

import json
from dataclasses import dataclass, field
import sqlite3
import asyncio
from typing import Any

from database.scripts.database import get_connection

@dataclass
class Entity:
    entity_uid: str
    entity_name: str
    entity_type: str
    aliases: list[str] = field(default_factory=list)
    listings: list[dict[str, Any]] = field(default_factory=list)
    country: str | None = None
    description: str | None = None
    status: str = "active"  # 'active', 'inactive', 'merged'


class EntityDatabase:
    def __init__(self, db_path: str = "market_intel.db") -> None:
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Initializes the SQLite database with the entity schema and indexes."""
        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        #     conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("""
                CREATE TABLE IF NOT EXISTS entities (
                    entity_uid       TEXT PRIMARY KEY,
                    entity_name      TEXT NOT NULL,
                    entity_type      TEXT NOT NULL,

                    aliases          TEXT NOT NULL DEFAULT '[]',
                    listings         TEXT NOT NULL DEFAULT '[]',

                    country     TEXT,
                    description      TEXT,

                    status           TEXT NOT NULL DEFAULT 'active'
                                     CHECK (status IN ('active', 'inactive', 'merged')),

                    created_at       TEXT NOT NULL DEFAULT
                                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

                    updated_at       TEXT NOT NULL DEFAULT
                                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

                    CHECK (json_valid(aliases)),
                    CHECK (json_valid(listings))
                );
            """)
        conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_entities_entity_name
                    ON entities(entity_name);
            """)
        conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_entities_type
                    ON entities(entity_type);
            """)
        conn.commit()

    def save_entity(self, entity: Entity) -> None:
        """Inserts or updates an entity in the database."""

        entity_name = entity.entity_name.strip().lower()

        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        conn.execute(
            """
                INSERT INTO entities (
                    entity_uid, entity_name, entity_type,
                    aliases, listings,
                    country, description, status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                ON CONFLICT(entity_uid) DO UPDATE SET
                    entity_name=excluded.entity_name,
                    entity_type=excluded.entity_type,
                    aliases=excluded.aliases,
                    listings=excluded.listings,
                    country=excluded.country,
                    description=excluded.description,
                    status=excluded.status,
                    updated_at=excluded.updated_at
            """,
            (
                entity.entity_uid,
                entity_name,
                entity.entity_type,
                json.dumps(entity.aliases),
                json.dumps(entity.listings),
                entity.country,
                entity.description,
                entity.status,
            ),
        )
        conn.commit()
        print(f"Entity with uid: {entity.entity_uid} saved successfully..")
    
    async def save_entity_async(self, entity: Entity) -> None:
        await asyncio.to_thread(self.save_entity, entity)

    def get_entity(self, entity_uid: str) -> Entity | None:
        """Retrieves a single entity by its unique ID."""

        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT entity_uid, entity_name, entity_type, aliases, listings,
                country, description, status
                FROM entities WHERE entity_uid = ?
            """,
            (entity_uid,),
        )
        row = cursor.fetchone()

        if not row:
            return None

        return Entity(
            entity_uid=row[0],
            entity_name=row[1],
            entity_type=row[2],
            aliases=json.loads(row[3]),
            listings=json.loads(row[4]),
            country=row[6],
            description=row[7],
            status=row[8],
        )

    async def get_entity_async(self, entity_uid: str) -> Entity | None:
        return await asyncio.to_thread(self.get_entity, entity_uid=entity_uid)

    def get_all_entities(self) -> list[Entity]:
        """Retrieves all entities from the database."""
        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("""
                SELECT entity_uid, entity_name, entity_type, aliases, listings, country, description, status 
                FROM entities
                """)
        rows = cursor.fetchall()

        return [
            Entity(
                entity_uid=row[0],
                entity_name=row[1],
                entity_type=row[2],
                aliases=json.loads(row[3]),
                listings=json.loads(row[4]),
                country=row[5],  # Fixed index from 6 to 5 based on SELECT order
                description=row[6],  # Fixed index from 7 to 6
                status=row[7],  # Fixed index from 8 to 7
            )
            for row in rows
        ]

    async def get_all_entities_async(self) -> list[Entity]:
        return await asyncio.to_thread(self.get_all_entities)

    def search_by_name(self, name: str) -> list[Entity]:
        """Performs a fast indexed lookup by normalized name."""
        query_normalized = name.strip().lower()
        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT entity_uid, entity_name, entity_type, aliases, listings,
                country, description, status
                FROM entities WHERE entity_name = ?
            """,
            (query_normalized,),
        )
        rows = cursor.fetchall()

        return [
            Entity(
                entity_uid=r[0],
                entity_name=r[1],
                entity_type=r[2],
                aliases=json.loads(r[3]),
                listings=json.loads(r[4]),
                country=r[6],
                description=r[7],
                status=r[8],
            )
            for r in rows
        ]

    async def search_by_name_async(self, name: str) -> list[Entity]:
        return await asyncio.to_thread(self.search_by_name, name=name)


    
# # --- Example Usage ---
# if __name__ == "__main__":
#     db = EntityDatabase("entities.db")

#     # Create an sample entity
#     sample_entity = Entity(
#         entity_uid="ENT_REL_001",
#         entity_name="Reliance Industries Limited",
#         entity_type="Company",
#         aliases=["Reliance Industries", "Reliance"],
#         listings=[{"ticker": "RELIANCE", "exchange": "NSE"}],
#         country="IN",
#         description="Conglomerate company",
#     )

#     # Save to DB
#     db.save_entity(sample_entity)

#     # Retrieve from DB
#     fetched = db.get_entity("ENT_REL_001")
#     print("Fetched Entity:", fetched)

#     # Search by normalized name index
#     found_list = db.search_by_name("reliance industries limited")
#     print(f"Found {len(found_list)} matching entities.")
