import sqlite3
from pathlib import Path
import asyncio

from database.scripts.database import get_connection

class EventNewsAssociation:
    def __init__(self, db_path: str = "market_intel.db"):
        self.db_path = db_path
        self._init_db()
        # self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _init_db(self) -> None:
        """Create the event-news association table and indexes."""

        connection = get_connection()

        try:
            cursor = connection.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS event_news_association (
                    event_uid TEXT NOT NULL,
                    news_id TEXT NOT NULL,

                    linked_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

                    PRIMARY KEY (event_uid, news_id)
                    FOREIGN KEY (event_uid) REFERENCES events(event_uid) ON DELETE CASCADE,

                    FOREIGN KEY (news_id) REFERENCES records(record_id) ON DELETE CASCADE
                );
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_event_news_event_uid
                ON event_news_association(event_uid)
            """)

            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_event_news_news_id
                ON event_news_association(news_id)
            """)

            connection.commit()

        except sqlite3.Error:
            connection.rollback()
            raise

    def add_record(self, event_uid: str, news_id: str) -> bool:
        """
        Associate a news article with an event.

        Returns:
            True  - A new association was inserted.
            False - The association already existed.
        """
        connection = get_connection()
        try:
            cursor = connection.cursor()
            cursor.execute(
                """
                INSERT OR IGNORE INTO event_news_association (
                    event_uid,
                    news_id
                )
                VALUES (?, ?)
                """,
                (event_uid, news_id),
            )
            inserted = cursor.rowcount > 0
            connection.commit()
            return inserted

        except Exception:
            connection.rollback()
            raise

        # finally:
        #     connection.close()

    async def add_record_async(self, event_uid: str, news_id: str) -> bool:
        return await asyncio.to_thread(self.add_record, event_uid=event_uid, news_id=news_id)


# if __name__ == "__main__":
#     creator = EventNewsAssociation()

#     creator._init_db()
#     print("Event-news database created successfully.")
