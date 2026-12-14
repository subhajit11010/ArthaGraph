import sqlite3
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timezone

from src.market_intel.news.schema import NormalizedItem
from database.scripts.database import get_connection

class NewsObjStore:
    def __init__(self, db_path: str = "market_intel.db"):
        self.db_path = db_path
        self._init_db()

    def _init_db(self):
        """Creates the structured table and necessary indexes."""
        conn = get_connection()
        # with sqlite3.connect(self.db_path) as conn:
        conn.execute("""
                CREATE TABLE IF NOT EXISTS records (
                    record_id TEXT PRIMARY KEY,
                    source_url TEXT,
                    source TEXT,
                    source_type TEXT,
                    document_url TEXT,
                    title TEXT,
                    content TEXT,
                    author TEXT,
                    content_hash TEXT,
                    language TEXT,
                    seen_at TEXT NOT NULL
                )
            """)
        # Index source_url for rapid uniqueness checks
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_content_hash ON records(content_hash)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_source_url ON records(source_url)")
        # conn.execute("CREATE INDEX IF NOT EXISTS idx_record_id ON records(record_id)")
        conn.commit()

    def upsert_record(self, record: NormalizedItem) -> bool:
        """Inserts a new record or updates existing ones on conflict."""
        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        conn.execute(
            """
                INSERT INTO records (
                    record_id, source_url, source, source_type, document_url, title, content, author, content_hash, language,
                    seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.record_id,
                record.url,
                record.source,
                record.source_type,
                record.metadata.get("document_url", None),
                record.title,
                record.content,
                record.author,
                record.content_hash,
                record.language,
                record.published_at.isoformat(),
            ),
        )
        conn.commit()
        return True

    async def upsert_record_async(self, record: NormalizedItem) -> bool:
        return await asyncio.to_thread(self.upsert_record, record=record)

    def get_record(self, record_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a record mapped cleanly back to a dictionary."""
        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        # Enable row factory to easily get dictionary outputs instead of raw tuples
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(
                "SELECT * FROM records WHERE record_id = ?", (record_id,)
            )
        row = cursor.fetchone()
        return dict(row) if row else None

    async def get_record_async(self, record_id: str) -> Optional[Dict[str, Any]]:
        return await asyncio.to_thread(self.get_record, record_id=record_id)

    def exist_content_hash(self, hash: str) -> bool:
        """Checks if a record with the exact content hash already exists in the database."""
        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        cursor = conn.execute(
            "SELECT 1 FROM records WHERE content_hash = ? LIMIT 1", (hash,)
        )
        # fetchone() returns a row tuple if found, or None if it doesn't exist
        return cursor.fetchone() is not None

    async def exist_content_hash_async(self, hash: str) -> bool:
        return await asyncio.to_thread(self.exist_content_hash, hash=hash)

    def exist_url(self, url: str) -> bool:
        """ checks whether the passed url already exists in the database"""
        # with sqlite3.connect(self.db_path) as conn:
        conn = get_connection()
        cursor = conn.execute(
            "SELECT 1 FROM records WHERE source_url = ? LIMIT 1", (url,)
        )
        return cursor.fetchone() is not None

    async def exist_url_async(self, url: str) -> bool:
        return await asyncio.to_thread(self.exist_url, url=url)

if __name__ == "__main__":

    async def main():
        record = NormalizedItem(
            record_id="E02",
            source="Reuters",
            source_type='news_article', 
            title="Tech Giant Announces Quarterly Earnings",
            content="""Stock market recommendations: Brigade Enterprises, Ceat, and Honasa have been picked as the top stocks to buy by Hitesh Rathi, Technical Analyst (Equity & Derivatives) at Angel One for November 13, 2026. Below are the details: Buy Brigade Enterprises at Rs 560-558; Stop Loss: Rs 540; Target: Rs 585-590 BRIGADE has a very strong support in the 520-500 band, where an upward sloping trendline has provided cushion to prices on repeated occasions, which is providing support this time as well. The formation of a 100% bullish pole from the same demand zone further underscores the presence of demand at lower levels. On the 0.25% Daily Renko charts, the stock has broken above the upward band of its Donchian channel, while also retesting it from above, indicating a possible short term trend reversal. Buy Ceat at Rs 3551-3545; Stop Loss: Rs 3410; Target: Rs 3850-3860 CEAT has found support yet again at 3100-mark, which has historically been a very strong support zone. The formation of a long bullish anchor column on its 0.25% P&F chart further validates the presence of strong demand at lower levels. A follow through buy of the same bullish anchor column, points towards a resumption of the ongoing bullish trend. A range breakout on 14-day RSI, suggests the presence of strong bullish momentum, which is further corroborated by a bullish cross over the 20 EMA over its 50 EMA. Buy Honasa at Rs 495-490; Stop Loss: Rs 465; Target: Rs 555-560 HONASA has triggered a range breakout on its Daily candlestick charts, after taking support near its prior swing lows. This breakout is reflected as a multi brick and a W-column breakout on its 0.25% Renko charts. On its P&F charts, as well, a follow through Double top buy, invalidating a major bearish set up, indicates that the control has shifted towards buyers. A range breakout on the 14-day RSI, suggests a strong tailwind of momentum behind the stock as well. (Disclaimer: Recommendations and views on the stock market, or any other asset classes or personal finance management tips given by experts and analysts are their own. These opinions do not represent the views of The Times of India.)""",
            content_hash="a1b2c3d4e5f6g7h8i9j0",
            author="subha",
            url="https://example.com",
            language="en",
            published_at=datetime(2026, 11, 14, 10, 30, tzinfo=timezone.utc),
            received_at=datetime.now(timezone.utc),
            metadata={
                "author": "Jane Doe",
                "tags": ["earnings", "tech"],
                "word_count": 450,
            }
        )

        news_store = NewsObjStore()
        await news_store.upsert_record_async(record)

    asyncio.run(main())