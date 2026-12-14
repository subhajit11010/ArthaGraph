from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
import sqlite3
import requests
import asyncio


@dataclass(frozen=True, slots=True)
class Listing:
    canonical_name: str
    ticker: str
    exchange: str
    aliases: tuple[str, ...] = ()


DB_FILE = "listings.db"


def init_db(db_path: str = DB_FILE) -> None:
    """Initialize the SQLite database and create the listings table if it doesn't exist."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                ticker TEXT PRIMARY KEY,
                exchange TEXT NOT NULL,
                canonical_name TEXT NOT NULL,
                aliases TEXT NOT NULL
            )
        """
        )
        conn.commit()


def fetch_and_store_nse_listings(db_path: str = DB_FILE) -> int:
    """Downloads the official NSE equity master CSV, parses it, and upserts into SQLite."""
    url = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/",
    }
    
    # NSE requires session cookies from the home page first
    session = requests.Session()
    session.get("https://www.nseindia.com", headers=headers, timeout=10)
    
    response = session.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    
    # Parse CSV using standard library
    csv_file = io.StringIO(response.text)
    reader = csv.DictReader(csv_file)
    
    records_to_insert = []
    for row in reader:
        ticker = row.get("SYMBOL", "").strip()
        canonical_name = row.get("NAME OF COMPANY", "").strip()
        
        if not ticker or not canonical_name:
            continue
            
        # Build smart aliases
        aliases_list = [canonical_name]
        cleaned = canonical_name.replace(" Limited", "").replace(" Ltd.", "").replace(" Ltd", "").strip()
        if cleaned != canonical_name:
            aliases_list.append(cleaned)
            
        # SQLite doesn't natively store tuples, so we serialize aliases to a JSON string
        records_to_insert.append(
            (ticker, "NSE", canonical_name, json.dumps(aliases_list))
        )
        
    # Bulk insert / upsert into SQLite
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO listings (ticker, exchange, canonical_name, aliases)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET
                exchange=excluded.exchange,
                canonical_name=excluded.canonical_name,
                aliases=excluded.aliases
        """,
            records_to_insert,
        )
        conn.commit()
        
    print(f"Successfully updated SQLite database with {len(records_to_insert)} NSE listings.")
    return len(records_to_insert)


def load_listings_from_db(db_path: str = DB_FILE) -> tuple[Listing, ...]:
    """Loads all listings from SQLite and converts them back into your Listing dataclass structure."""
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT canonical_name, ticker, exchange, aliases FROM listings")
        rows = cursor.fetchall()
        
    listings = []
    for canonical_name, ticker, exchange, aliases_json in rows:
        listings.append(
            Listing(
                canonical_name=canonical_name,
                ticker=ticker,
                exchange=exchange,
                aliases=tuple(json.loads(aliases_json)),
            )
        )
        
    return tuple(listings)

async def load_listings_from_db_async(db_path: str = DB_FILE) -> tuple[Listing, ...]:
    return await asyncio.to_thread(load_listings_from_db, db_path=db_path)

# --- Example Usage ---
if __name__ == "__main__":
    # 1. Fetch and save to SQLite (Run this once a day/week via cron job or script)
    # fetch_and_store_nse_listings()
    
    # 2. Load instantly into memory whenever your application starts
    LISTINGS = load_listings_from_db()
    
    print(f"Loaded {len(LISTINGS)} listings into memory from SQLite.")
    print("Sample listings:", LISTINGS[:3])