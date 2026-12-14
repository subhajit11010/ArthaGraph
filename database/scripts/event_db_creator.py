from __future__ import annotations

import json
from dataclasses import dataclass, field
import sqlite3
import asyncio
from typing import Any, TypedDict
from datetime import datetime

from database.scripts.database import get_connection


class EventParticipant(TypedDict):
    entity_id: str
    role: str
    relationship: str


class EventAttribute(TypedDict):
    attribute_type: str
    name: str
    value: Any


@dataclass
class Event:
    event_uid: str
    event_type: str
    description: str

    participants: list[EventParticipant] = field(default_factory=list)
    attributes: list[EventAttribute] = field(default_factory=list)

    event_date: datetime | None = None
    reporting_period: str | None = None

    status: str = "ongoing"
    evidence: str = ""
    num_occurrences: int = 1


class EventDatabase:
    def __init__(self, db_path: str = "market_intel.db") -> None:
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        """Initializes the SQLite database with the event schema and indexes."""

        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        #     conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    event_uid        TEXT PRIMARY KEY,
                    event_type       TEXT NOT NULL,
                    description      TEXT NOT NULL,

                    participants     TEXT NOT NULL DEFAULT '[]',
                    attributes       TEXT NOT NULL DEFAULT '[]',

                    event_date       TEXT,
                    reporting_period TEXT,

                    status           TEXT NOT NULL DEFAULT 'unknown'
                                     CHECK (status IN ('past', 'ongoing', 'future', 'unknown')),
                    evidence         TEXT NOT NULL DEFAULT '',

                    num_occurrences INT NOT NULL DEFAULT 1 CHECK (num_occurrences >= 1),

                    created_at       TEXT NOT NULL DEFAULT
                                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                    updated_at       TEXT NOT NULL DEFAULT
                                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

                    CHECK (json_valid(participants)),
                    CHECK (json_valid(attributes))
                );
            """)
        conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_events_type
                    ON events(event_type);
            """)

        conn.commit()

    def save_event(self, event: Event) -> None:
        """Inserts or updates an event in the database."""
        date_str = event.event_date.isoformat() if event.event_date else None

        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        conn.execute(
            """
                INSERT INTO events (
                    event_uid, event_type, description,
                    participants, attributes, event_date, reporting_period,
                    status, evidence, num_occurrences, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
                ON CONFLICT(event_uid) DO UPDATE SET
                    event_type=excluded.event_type,
                    description=excluded.description,
                    participants=excluded.participants,
                    attributes=excluded.attributes,
                    event_date=excluded.event_date,
                    reporting_period=excluded.reporting_period,
                    status=excluded.status,
                    evidence=excluded.evidence,
                    num_occurrences=excluded.num_occurrences,
                    updated_at=excluded.updated_at
            """,
            (
                event.event_uid,
                event.event_type,
                event.description,
                json.dumps(event.participants),
                json.dumps(event.attributes),
                date_str,
                event.reporting_period,
                event.status,
                event.evidence,
                event.num_occurrences,
            ),
        )
        conn.commit()

    async def save_event_async(self, event: Event) -> None:
        return await asyncio.to_thread(self.save_event, event=event)

    def get_event(self, event_uid: str) -> Event | None:
        """Retrieves a single event by its unique ID."""

        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT event_uid, event_type, description,
                       participants, attributes, event_date, reporting_period,
                       status, evidence, num_occurrences
                FROM events WHERE event_uid = ?
            """,
            (event_uid,),
        )
        row = cursor.fetchone()

        if not row:
            return None

        event_date_parsed = datetime.fromisoformat(row[5]) if row[5] else None

        return Event(
            event_uid=row[0],
            event_type=row[1],
            description=row[2],
            participants=json.loads(row[3]),
            attributes=json.loads(row[4]),
            event_date=event_date_parsed,
            reporting_period=row[6],
            status=row[7],
            evidence=row[8],
            num_occurrences=row[9]
        )

    async def get_event_async(self, event_uid: str) -> Event | None:
        return await asyncio.to_thread(self.get_event, event_uid=event_uid)

    def search_by_type(self, event_type: str) -> list[Event]:
        """Performs a fast indexed lookup by event type."""
        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
                SELECT event_uid, event_type, description,
                       participants, attributes, event_date, reporting_period,
                       status, evidence, num_occurrences
                FROM events WHERE event_type = ?
            """,
            (event_type,),
        )
        rows = cursor.fetchall()

        results = []
        for r in rows:
            event_date_parsed = datetime.fromisoformat(r[5]) if r[5] else None
            results.append(
                Event(
                    event_uid=r[0],
                    event_type=r[1],
                    description=r[2],
                    participants=json.loads(r[3]),
                    attributes=json.loads(r[4]),
                    event_date=event_date_parsed,
                    reporting_period=r[6],
                    status=r[7],
                    evidence=r[8],
                    num_occurrences=r[9]
                )
            )
        return results

    async def search_by_type_async(self, event_type: str) -> list[Event]:
        return await asyncio.to_thread(self.search_by_type, event_type=event_type)

# --- Example Usage ---
if __name__ == "__main__":
    db = EventDatabase("events.db")

    # Create a sample event
    sample_event = Event(
                event_uid="V1",
                event_type="listing_announcement",
                description="NSE listed Jio Platforms (JPL) three days ago.",
                participants=[
                    {
                        "entity_id": "E1",
                        "role": "listing_exchange",
                        "relationship": "initiated",
                    },
                    {
                        "entity_id": "E2",
                        "role": "listed_company",
                        "relationship": "affected",
                    },
                    {
                        "entity_id": "E3",
                        "role": "listed_instrument",
                        "relationship": "affected",
                    },
                ],
                attributes=[
                    {
                        "attribute_type": "time_duration",
                        "name": "time_since_listing",
                        "value": "3 days",
                    }
                ],
                event_date=None,
                reporting_period=None,
                status="past",
                evidence="NSE has listed JIO platforms (JPL) 3 days ago",
                num_occurrences=1
            )

    # Save to DB
    db.save_event(sample_event)

    # Retrieve from DB
    fetched = db.get_event("V1")
    print("Fetched Event:", fetched)

    # Search by event type index
    found_list = db.search_by_type("FinancialResults")
    print(f"Found {len(found_list)} matching events.")
