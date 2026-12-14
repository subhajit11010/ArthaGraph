"""The matching process should follow this priority:
1. Exact exchange + ticker match.
2. Exact permanent identifier (ISIN, CIK, LEI, etc.).
3. Exact canonical name match.
4. Alias match.
5. Fuzzy name matching as a candidate-generation method.
6. Ambiguous matches go to an unresolved state rather than being automatically merged."""

from __future__ import annotations

import re
import unicodedata
from typing import Any 
import asyncio

from src.market_intel.utils.hash import create_text_hash
from src.market_intel.nlp.ticker_mapper import TickerMapper
from database.scripts.entity_db_creator import Entity, EntityDatabase
from src.market_intel.nlp.schema import RawEntitySchema
from scripts.listing_creator import Listing


COMPANY_ENTITY_TYPES =  ["company","subsidiary","financial_institution","government_agency","regulatory_body","central_bank","stock_exchange","brokerage_firm", "credit_rating_agency","investment_fund"]

class EntityResolutionEngine:
    """
    Resolve extracted entities against the persistent entity database.

    Resolution priority:
        1. Exact ticker + exchange listing match
        2. Exact canonical name match
        3. Exact alias match
        4. Create a new persistent entity

    Contextual values such as amounts, percentages, dates, ratings, and
    price targets should never be passed to this engine as entities.
    """

    def __init__(self, entity_db_path: str = "market_intel.db"):
        self.entity_db_path = entity_db_path
        self.entity_db = EntityDatabase(entity_db_path)
        self.ticker_mapper: TickerMapper | None = None

    @classmethod
    async def create(cls, entity_db_path: str = "market_intel.db"):
        engine = cls(entity_db_path)
        engine.ticker_mapper = await TickerMapper.create()
        return engine

    async def run(self, e: RawEntitySchema) -> Entity:
        """
        Resolve an extracted entity or create a new database record.

        Returns:
            The matching existing Entity, or the newly created Entity.
        """
        name = self._get(e, "canonical_name")
        if not name:
            name = self._get(e, "mention")

        if not isinstance(name, str) or not name.strip():
            raise ValueError("RawEntitySchema must contain a non-empty entity name")

        name = name.strip()
        entity_type = self._get(e, "entity_type")
        ticker = self._get(e, "ticker")
        exchange = self._get(e, "exchange")
        country = None if e.entity_type != "country" else e.canonical_name or e.mention
        description = name

        # aliases = self._normalise_aliases(
        #     self._get(e, "aliases", []) or [],
        #     exclude=name,
        # )

        # A ticker match is meaningful only for entity types that represent
        # listed securities or entities with explicit listing information.
        listing = await self._resolve_listing(name, ticker, exchange, entity_type)

        # with EntityDatabase(self.entity_db_path) as db:
        entities = await self._get_all_entities(self.entity_db)

        # 1. Match by explicit listing identity.
        if listing:
            matched = self._find_listing_match(entities, listing)
            if matched:
                return await self._merge_metadata(
                    self.entity_db, name, matched, listing, country, description
                )

        # 2. Match canonical names.
        matched = self._find_name_match(
            entities, name, entity_type, aliases=True
        )
        if matched:
            return await self._merge_metadata(
                self.entity_db, name, matched, listing, country, description
            )

            # # 3. Match aliases.
            # matched = self._find_name_match(
            #     entities, name, entity_type, aliases=True
            # )
            # if matched:
            #     return self._merge_metadata(
            #         db, matched, aliases, listing, country, description
            #     )

            # 4. No match: create a new persistent entity.
        new_entity = Entity(
            entity_uid=self._make_entity_uid(name, entity_type),
            entity_name=name,
            entity_type=entity_type,
            aliases=[],
            listings=[listing] if listing else [],
            country=country,
            description=description,
            status="active",
        )

        await self._upsert_entity(self.entity_db, new_entity)
        return new_entity

    # ------------------------------------------------------------------
    # Input handling
    # ------------------------------------------------------------------

    @staticmethod
    def _get(obj: Any, key: str, default: Any = None) -> Any:
        """Support both Pydantic-style objects and dictionaries."""
        if isinstance(obj, dict):
            return obj.get(key, default)
        return getattr(obj, key, default)

    @staticmethod
    def _normalise_name(value: str) -> str:
        """Normalize names for conservative exact matching."""
        value = unicodedata.normalize("NFKC", value)
        value = value.casefold().strip()
        value = re.sub(r"[^\w\s&.-]", " ", value)
        return re.sub(r"\s+", " ", value).strip()

    def _normalise_aliases(
        self,
        aliases: list[str],
        exclude: str,
    ) -> list[str]:
        result: list[str] = []
        seen = {self._normalise_name(exclude)}

        for alias in aliases:
            if not isinstance(alias, str) or not alias.strip():
                continue

            alias = alias.strip()
            normalized = self._normalise_name(alias)

            if normalized and normalized not in seen:
                seen.add(normalized)
                result.append(alias)

        return result

    # ------------------------------------------------------------------
    # Database adapter methods
    # ------------------------------------------------------------------

    @staticmethod
    async def _get_all_entities(db: EntityDatabase) -> list[Entity]:
        """
        Adapt this method to your EntityDatabase API.

        Expected result: list[Entity], including aliases and listings.
        """
        return await db.get_all_entities_async()

    @staticmethod
    async def _upsert_entity(db: EntityDatabase, entity: Entity) -> None:
        """Adapt this method to your EntityDatabase insertion API."""
        await db.save_entity_async(entity)

    # @staticmethod
    # def _update_entity(db: EntityDatabase, entity: Entity) -> None:
    #     """Adapt this method to your EntityDatabase update API."""
    #     db.update_entity(entity)

    # ------------------------------------------------------------------
    # Listing resolution
    # ------------------------------------------------------------------

    async def _resolve_listing(
        self,
        entity_name: str,
        ticker: str | None,
        exchange: str | None,
        entity_type: str | None,
    ) -> dict[str, Any] | None:

        if entity_type not in COMPANY_ENTITY_TYPES:
            return None

        if not ticker or not ticker.strip():
            listing = await self.ticker_mapper.lookup(company_name=entity_name, exchange=exchange)
            if listing:
                result: dict[str, Any] = {}
                result["ticker"] = listing.ticker.strip().upper()
                result["exchange"] = listing.exchange.strip().upper() if listing.exchange else None
                result["aliases"] = list(listing.aliases)
                return result
            else:
                return None

        else:
            listing = await self.ticker_mapper.lookup_by_ticker_async(ticker=ticker)
            print(listing)
            if listing:
                result: dict[str, Any] = {}
                result["ticker"] = listing.ticker.strip().upper()
                result["exchange"] = listing.exchange.strip().upper() if listing.exchange else None
                result["aliases"] = list(listing.aliases)
                return result
            else:
                return None

    @staticmethod
    def _find_listing_match(
        entities: list[Entity],
        listing: dict[str, Any],
    ) -> Entity | None:
        ticker = listing["ticker"].upper()
        exchange = listing.get("exchange")

        matches: list[Entity] = []

        for entity in entities:
            for existing in entity.listings or []:
                existing_ticker = str(
                    existing.get("ticker", "")
                ).strip().upper()

                existing_exchange = existing.get("exchange")
                if existing_exchange:
                    existing_exchange = str(existing_exchange).strip().upper()

                if existing_ticker != ticker:
                    continue

                # If the incoming listing specifies an exchange, require
                # the existing listing to agree.
                if exchange and existing_exchange != exchange:
                    continue

                matches.append(entity)

        # Ambiguous listings must not silently resolve to an arbitrary entity.
        unique_matches = {
            entity.entity_uid: entity for entity in matches
        }

        if len(unique_matches) == 1:
            return next(iter(unique_matches.values()))

        if len(unique_matches) > 1:
            raise ValueError(
                f"Ambiguous listing match for {ticker} ({exchange}); "
                "multiple persistent entities contain this listing."
            )

        return None

    # ------------------------------------------------------------------
    # Name and alias matching
    # ------------------------------------------------------------------

    def _find_name_match(
        self,
        entities: list[Entity],
        name: str,
        entity_type: str | None,
        aliases: bool,
    ) -> Entity | None:

        target = self._normalise_name(name)
        matches: list[Entity] = []

        for entity in entities:
            # Avoid matching different entity categories solely because
            # their names happen to be identical.
            if entity_type and entity.entity_type != entity_type:
                continue

            if aliases:
                candidates = entity.aliases or []
                candidates.append(entity.entity_name)
            else:
                candidates = [entity.entity_name]

            if any(
                self._normalise_name(candidate) == target
                for candidate in candidates
                if isinstance(candidate, str)
            ):
                matches.append(entity)

        unique_matches = {
            entity.entity_uid: entity for entity in matches
        }

        if len(unique_matches) == 1:
            return next(iter(unique_matches.values()))

        if len(unique_matches) > 1:
            raise ValueError(
                f"Ambiguous entity name match for {name!r}. "
                "Multiple entities share this canonical name or alias."
            )

        return None

    # ------------------------------------------------------------------
    # Metadata merging
    # ------------------------------------------------------------------

    async def _merge_metadata(
        self,
        db: EntityDatabase,
        curr_entity_name: str,
        entity: Entity,
        listing: dict[str, Any] | None,
        country: str | None,
        description: str | None,
    ) -> Entity:

        print(f"Entity with uid: {entity.entity_uid} already exists.")
        changed = False

        norm_name = self._normalise_name(curr_entity_name)
        existing_aliases = {
            self._normalise_name(a)
            for a in (entity.aliases or [])
            if isinstance(a, str)
        }

        if norm_name not in existing_aliases:
            existing_aliases.add(norm_name)
            changed = True

        if listing:
            existing_listings = {
                self._listing_key(item)
                for item in (entity.listings or [])
            }

            if self._listing_key(listing) not in existing_listings:
                entity.listings.append(listing)
                entity.aliases = self._normalise_aliases([*entity.aliases, *listing["aliases"]], exclude=entity.entity_name)
                # entity.aliases.extend(listing["aliases"])

                # unique_aliases = set(entity.aliases)
                # entity.aliases = list(unique_aliases)
                changed = True

        if not entity.country and country:
            entity.country = country
            changed = True

        if not entity.description and description:
            entity.description = description
            changed = True

        if changed:
            await self._upsert_entity(db, entity)

        return entity

    @staticmethod
    def _listing_key(listing: dict[str, Any]) -> tuple[str, str]:
        ticker = str(listing.get("ticker", "")).strip().upper()
        exchange = str(listing.get("exchange", "")).strip().upper()
        return ticker, exchange

    # ------------------------------------------------------------------
    # Stable ID generation
    # ------------------------------------------------------------------

    def _make_entity_uid(
        self,
        name: str,
        entity_type: str | None,
    ) -> str:
        """
        Generate a deterministic ID from entity type and canonical name.

        If your database already generates entity_uid values, use its
        existing ID generator instead.
        """
        import hashlib

        identity = (
            f"{(entity_type or 'unknown').strip().casefold()}:"
            f"{self._normalise_name(name)}"
        )

        # digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]
        digest = create_text_hash(identity)
        return f"ent_{digest}"


# if __name__ == "__main__":

#     entity_db_path = "market_intel.db"
#     engine = EntityResolutionEngine(entity_db_path=entity_db_path)

#     e1 = RawEntitySchema(
#             entity_id="E1",
#             mention="NSE",
#             canonical_name="National Stock Exchange of India",
#             entity_type="stock_exchange",
#             ticker=None,
#             exchange=None,
#             attributes={},
#             evidence="NSE has listed JIO platforms (JPL) 3 days ago",
#     )

#     e2 = RawEntitySchema(
#             entity_id="E2",
#             mention="JIO platforms",
#             canonical_name="Jio Platforms Limited",
#             entity_type="company",
#             ticker=None,
#             exchange=None,
#             attributes={},
#             evidence="NSE has listed JIO platforms (JPL) 3 days ago",
#     )
#     e3 = RawEntitySchema(
#         entity_id="E3",
#         mention="JPL",
#         canonical_name="Jio Platforms Limited",
#         entity_type="stock",
#         ticker="JPL",
#         exchange="NSE",
#         attributes={},
#         evidence="NSE has listed JIO platforms (JPL) 3 days ago",
#     )

#     # first = engine.run(e1)
#     second = engine.run(e3)

#     # assert first.entity_uid == second.entity_uid
#     # assert len(engine.entity_db.get_all_entities()) == 1
#     # print(f"Passed: both resolutions returned {first.entity_uid}")

#     # print(engine._get(e1, "canonical_name"))
