from __future__ import annotations

import re
from dataclasses import dataclass
import sqlite3
import json
import asyncio

from scripts.listing_creator import Listing, load_listings_from_db_async

EXCHANGE_ALIASES: dict[str, str] = {
    "NSE": "NSE",
    "NSE INDIA": "NSE",
    "NATIONAL STOCK EXCHANGE OF INDIA": "NSE",
    "NASDAQ": "NASDAQ",
    "NASDAQ GLOBAL SELECT MARKET": "NASDAQ",
    "NASDAQ STOCK MARKET": "NASDAQ",
    "NYSE": "NYSE",
    "NEW YORK STOCK EXCHANGE": "NYSE",
    "BSE": "BSE",
    "BSE INDIA": "BSE",
    "BOMBAY STOCK EXCHANGE": "BSE",
}


class TickerMapper:
    def __init__(self, listings: tuple[Listing, ...] | None = None, db_path: str = "listings.db") -> callable:
        self.db_path = db_path
        self.listings = listings

    @classmethod
    async def create(cls, db_path: str = "listings.db") -> TickerMapper:
        listings = await load_listings_from_db_async(db_path)
        return cls(listings, db_path)

    def normalize_name(self, value: str) -> str:
        """Normalize names and aliases for comparison."""
        return re.sub(r"[^a-z0-9]", "", value.casefold())

    def normalize_exchange(self, exchange: str | None) -> str | None:
        """Return the canonical exchange name, if recognized."""
        if not exchange:
            return None

        cleaned = " ".join(exchange.strip().upper().split())
        return EXCHANGE_ALIASES.get(cleaned)

    async def _load_from_db(self):
        return await load_listings_from_db_async(self.db_path)

    async def lookup(self,company_name: str,exchange: str | None = None,) -> Listing | None:
        """
        Resolve a company name or alias to a listing.

        Returns None when no match exists or multiple listings
        remain possible. Supplying an exchange narrows the search.
        """
        if not company_name:
            return None

        query = self.normalize_name(company_name).strip().lower()
        # print(f"Query: {query}")
        candidates: list[Listing] = []

        for listing in self.listings:
            if self.normalize_exchange(exchange) is not None:
                if listing.exchange.upper() != exchange.upper():
                    continue

            canonical_match = self.normalize_name(listing.canonical_name).strip().lower() == query
            alias_match = any(self.normalize_name(alias).strip().lower() == query for alias in listing.aliases)
            ticker_match = self.normalize_name(listing.ticker).strip().lower() == query

            if canonical_match or alias_match or ticker_match:
                candidates.append(listing)

        if len(candidates) == 1:
            return candidates[0]

        return None

    def lookup_by_ticker(self, ticker: str) -> Listing | None:
        """
            Returns the listing based on the ticker. Return None if the ticker doesnt exist in the database.
        """
        if ticker == "":
            raise ValueError("Ticker passed to ticker mapper can't be an empty string.")

        ticker = ticker.strip().upper()

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT canonical_name, ticker, exchange, aliases 
                FROM listings 
                WHERE UPPER(ticker) = ? 
                OR EXISTS (
                    SELECT 1 
                    FROM json_each(listings.aliases) 
                    WHERE UPPER(json_each.value) = ?
                )
                """,
                (ticker, ticker)
            )
            row = cursor.fetchone()

            if row is None:
                return None

        canonical_name, db_ticker, exchange, raw_aliases = row

        if raw_aliases:
            aliases_tuple = tuple(json.loads(raw_aliases))
        else:
            aliases_tuple = ()

        return Listing(
            canonical_name=canonical_name,
            ticker=db_ticker,
            exchange=exchange,
            aliases=aliases_tuple,
        )

    async def lookup_by_ticker_async(self, ticker: str) -> Listing | None:
        return await asyncio.to_thread(self.lookup_by_ticker, ticker=ticker)

    # def lookup_ticker(
    #     self,
    #     ticker: str,
    #     exchange: str,
    # ) -> Listing | None:
    #     """Resolve a ticker only when its exchange is known."""
    #     normalized_exchange = normalize_exchange(exchange)

    #     if normalized_exchange is None or not ticker.strip():
    #         return None

    #     return self._ticker_index.get((normalized_exchange, ticker.strip().casefold()))

if __name__ == "__main__":
    listing = TickerMapper()

    ticker_obj = listing.lookup("angel one")
    print(ticker_obj)
