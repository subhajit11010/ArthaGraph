from __future__ import annotations

from datetime import datetime, date
from rapidfuzz import fuzz
from difflib import SequenceMatcher
import asyncio
from typing import Any
from uuid import uuid4
import re

from database.scripts.event_db_creator import EventDatabase, Event
from database.scripts.event_news_association_db import EventNewsAssociation
from src.market_intel.nlp.schema import RawEventSchema
from src.market_intel.utils.hash import create_text_hash
from src.market_intel.utils.event_mapper import PolarityAwareEventMapper
from src.market_intel.agents.sentence_sim_v1 import SentenceSimilarityModelSmall
from src.market_intel.nlp.event_date_extractor import EventDateExtractor
from database.scripts.database import get_connection

class EventResolutionEngine:
    """
    Resolves extracted events against previously persisted events.

    Responsibilities:
        1. Validate extracted event data.
        2. Find potential duplicate events.
        3. Calculate deterministic similarity scores.
        4. Update an existing event when a strong match is found.
        5. Insert a new event when no sufficiently strong match exists.

    Assumption:
        Entity linking has already been completed. Therefore, participant
        entity_ids refer to persistent entity UIDs.
    """

    def __init__(self, event_db_path: str = "market_intel.db", sent_sim_model: SentenceSimilarityModelSmall = None):
        self.event_db_path = event_db_path
        self.event_news_assoc_db_path = event_db_path
        self.event_db = EventDatabase(event_db_path)
        self.event_news_assoc_db = EventNewsAssociation(self.event_news_assoc_db_path)
        self.sent_sim_model = sent_sim_model
        self.event_date_extractor = EventDateExtractor()

    MATCH_THRESHOLD = 0.82

    WEIGHTS = {
        "participants": 0.40,
        "description": 0.25,
        "attributes": 0.20,
        "event_date": 0.15,
    }

    async def run(
        self,
        event: RawEventSchema,
        source_id: str,
        event_published_at: datetime,
        event_mapper: PolarityAwareEventMapper
    ) -> Event:
        """
        Resolve one extracted event.

        Returns: Existing updated Event, or newly inserted Event.
        """

        self._validate_raw_event(event)

        candidate = self._convert_to_event(event, event_published_at=event_published_at)

        similar_event_types = event_mapper.get_similar_events(candidate.event_type)
        similar_events = []
        for e in similar_event_types:
            similar_events.extend(await self.event_db.search_by_type_async(e["event"]))

        existing_events = await self.event_db.search_by_type_async(candidate.event_type)

        existing_events.extend(similar_events)

        best_match = None
        best_score = 0.0

        for existing in existing_events:
            score = self._calculate_similarity(
                candidate,
                existing,
            )

            if score > best_score:
                best_score = score
                best_match = existing

        # if best_match is not None and best_score >= self.MATCH_THRESHOLD:

        #     resolved_event = self._merge_events(
        #         existing=best_match,
        #         incoming=candidate,
        #     )
        # else:
        #     resolved_event = candidate

        is_match = best_match is not None and best_score >= self.MATCH_THRESHOLD

        if is_match:
            resolved_event = self._merge_events(
                existing=best_match,
                incoming=candidate,
            )
        else:
            resolved_event = candidate
            await self.event_db.save_event_async(resolved_event)

        print("##### BEST MATCH #####")
        print(best_match)
        print("##### BEST SCORE ######")
        print(best_score)

        print("###### DEBUG ##########")
        conn = get_connection()
        print(conn.execute(
            "SELECT record_id FROM records WHERE record_id = ?", (source_id,)
        ).fetchone())
        print(conn.execute(
            "SELECT event_uid FROM events WHERE event_uid = ?", (resolved_event.event_uid,)
        ).fetchone())
        print("###### DEBUG COMPLETED##### ")

        is_new_association = await self.event_news_assoc_db.add_record_async(
            event_uid=resolved_event.event_uid,
            news_id=source_id,
        )
        if is_match and is_new_association:
            resolved_event.num_occurrences += 1
            await self.event_db.save_event_async(resolved_event)

        # # inserting the resolved event
        # self.event_db.save_event(resolved_event)

        return resolved_event

    def _validate_raw_event(self, event: RawEventSchema) -> None:

        if not event.event_type.strip():
            raise ValueError("Event type cannot be empty.")

        if not event.description.strip():
            raise ValueError("Event description cannot be empty.")

        if not event.status.strip():
            raise ValueError("Event status cannot be empty.")

        for participant in event.participants:

            required_fields = {
                "entity_id",
                "role",
                "relationship",
            }

            if not required_fields.issubset(type(participant).model_fields.keys()):
                raise ValueError(f"Invalid event participant: {participant}")

            if not participant.entity_id:
                raise ValueError("Participant entity_id cannot be empty.")

            if not participant.entity_id.startswith("ent_"):
                raise ValueError(f"Participant entity_id must be a valid uid: {participant.entity_id}")

        for attribute in event.attributes:

            required_fields = {
                "attribute_type",
                "name",
                "value",
            }

            if not required_fields.issubset(type(attribute).model_fields.keys()):
                raise ValueError(f"Invalid event attribute: {attribute}")

    def _make_event_uid(
        self
    ) -> str:
        """
            Generate event uid from the UUID lib. Here I will not use text hash this time because the event text can be ambiguous and may not be a candidate for text hashing. So create the hash directly.
        """
        return f"evt_{uuid4().hex}"

    def _convert_to_event(      # This method will also take the event published date to get the event date from description
        self,
        raw_event: RawEventSchema,
        event_published_at: datetime
    ) -> Event:

        return Event(
            event_uid=self._make_event_uid(),
            event_type=raw_event.event_type,
            description=raw_event.description,
            participants=[participant.model_dump() for participant in raw_event.participants],
            attributes=[attribute.model_dump() for attribute in raw_event.attributes],
            event_date=self.event_date_extractor.run(raw_event, event_published_at=event_published_at),
            reporting_period=raw_event.reporting_period,
            status=raw_event.status,
            evidence=raw_event.evidence,
            num_occurrences=1
        )

    def _calculate_similarity(
        self,
        incoming: Event,
        existing: Event,
    ) -> float:
        """
        Returns a score between 0 and 1.

        Events with different types cannot match.

        Conflicting dates or reporting periods prevent matching.
        Missing dates do not automatically count as a match.
        """

        # if incoming.event_type != existing.event_type:
        #     return 0.0

        # A known date conflict is a strong indication that these
        # are different occurrences of the same event type.
        # if self._has_date_conflict(incoming, existing):
        #     return 0.0
        if self._has_reporting_period_conflict(incoming, existing):
            return 0.0

        scores = {}

        scores["participants"] = self._participant_similarity(
            incoming.participants,
            existing.participants,
        )

        scores["description"] = self._description_similarity(
            incoming.description,
            existing.description,
        )

        scores["attributes"] = self._attribute_similarity(
            incoming.attributes,
            existing.attributes,
        )

        # Only compare event dates when both are known.
        if incoming.event_date is not None and existing.event_date is not None:
            scores["event_date"] = self._date_similarity(
                incoming.event_date,
                existing.event_date,
            )

        # Renormalize weights when a field is unavailable.
        available_weight = sum(self.WEIGHTS[key] for key in scores)

        if available_weight == 0:
            return 0.0

        final_score = (
            sum(scores[key] * self.WEIGHTS[key] for key in scores) / available_weight
        )

        return round(final_score, 4)

    def _participant_similarity(
        self,
        incoming: list[dict[str, Any]],
        existing: list[dict[str, Any]],
    ) -> float:

        if not incoming or not existing:
            return 0.0

        incoming_set = {
            (
                p["entity_id"],
                p["relationship"],
            )
            for p in incoming
        }

        existing_set = {
            (
                p["entity_id"],
                p["relationship"],
            )
            for p in existing
        }

        union = incoming_set | existing_set
        intersection = incoming_set & existing_set

        return len(intersection) / len(union) if union else 0.0

    def _description_similarity(
        self,
        incoming: str,
        existing: str,
    ) -> float:

        incoming = self._normalize_text(incoming)
        existing = self._normalize_text(existing)

        if not incoming or not existing:
            return 0.0

        em1 = self.sent_sim_model.encode_sentence(incoming)
        em2 = self.sent_sim_model.encode_sentence(existing)
        return self.sent_sim_model.get_similarities(em1, em2)
        # return SequenceMatcher(
        #     None,
        #     incoming,
        #     existing,
        # ).ratio()

    # Attribute simialarity and it's utility functions
    def _extract_number(self, text: str) -> float | None:
        """General-purpose extractor for any numeric value hidden in text."""
        cleaned = self._normalize_text(text)
        # Find all numbers (including decimals and negatives)
        numbers = re.findall(r'-?\d+(?:\.\d+)?', cleaned)
        if numbers:
            try:
                return float(numbers[0])
            except ValueError:
                return None
        return None

    def _value_similarity(self, val1: Any, val2: Any) -> float:
        """
        Computes similarity between two arbitrary values (text, numbers, booleans, etc.).
        """
        str_v1 = self._normalize_text(val1)
        str_v2 = self._normalize_text(val2)

        if str_v1 == str_v2:
            return 1.0

        # Check if both values contain parseable numbers
        num1 = self._extract_number(str_v1)
        num2 = self._extract_number(str_v2)

        if num1 is not None and num2 is not None:
            if num1 == num2:
                return 1.0
            max_val = max(abs(num1), abs(num2))
            if max_val == 0:
                return 1.0
            # Relative closeness score mapped to [0, 1]
            diff = abs(num1 - num2)
            return max(0.0, 1.0 - (diff / max_val))

        # Fallback to general fuzzy token matching for free-form text/categories
        return fuzz.WRatio(str_v1, str_v2) / 100.0

    def _attribute_similarity(
        self,
        incoming: list[dict[str, Any]],
        existing: list[dict[str, Any]],
    ) -> float:

        """
        Computes a generalized similarity score between two lists of attributes,
        handling arbitrary names, types, and values using fuzzy matching.
        """
        # if not incoming or not existing:
        #     return 0.0

        # incoming_map = {
        #     (a["attribute_type"], a["name"]): self._normalize_text(str(a["value"]))
        #     for a in incoming
        # }

        # existing_map = {
        #     (a["attribute_type"], a["name"]): self._normalize_text(str(a["value"]))
        #     for a in existing
        # }

        # common_keys = incoming_map.keys() & existing_map.keys()

        # if not common_keys:
        #     return 0.0

        # matching_values = sum(
        #     incoming_map[key] == existing_map[key] for key in common_keys
        # )

        # # Compare common attribute names and values.
        # union_size = len(incoming_map.keys() | existing_map.keys())

        # return matching_values / union_size if union_size else 0.0

        total_score = 0.0
        max_attributes = max(len(incoming), len(existing))
        used_existing_indices = set()

        # Greedy bipartite matching: pair each incoming attribute with the best available existing attribute
        for inc in incoming:
            best_pair_score = 0.0
            best_ext_idx = -1

            inc_type = self._normalize_text(inc.get("attribute_type", ""))
            inc_name = self._normalize_text(inc.get("name", ""))
            inc_val = inc.get("value", "")

            for idx, ext in enumerate(existing):
                if idx in used_existing_indices:
                    continue

                ext_type = self._normalize_text(ext.get("attribute_type", ""))
                ext_name = self._normalize_text(ext.get("name", ""))
                ext_val = ext.get("value", "")

                # 1. Type Match Bonus/Penalty
                # If attribute types are defined and completely different, heavily penalize unless names match strongly
                type_match = 1.0
                if inc_type and ext_type and inc_type != ext_type:
                    type_match = 0.5  # Soft penalty in case LLM categorized slightly differently

                # 2. Name Similarity (WRatio handles acronyms, word ordering, and synonyms well)
                name_sim = fuzz.WRatio(inc_name, ext_name) / 100.0

                # Skip if names have virtually nothing in common to optimize performance
                if name_sim < 0.25:
                    # inc_name += "_new"
                    # inc["name"] = inc_name
                    continue

                # 3. Value Similarity
                val_sim = self._value_similarity(inc_val, ext_val)

                # Combined attribute similarity score
                # Name and value are heavily weighted; type match acts as a scaling factor
                combined_score = ((0.45 * name_sim) + (0.55 * val_sim)) * type_match

                if combined_score > best_pair_score:
                    best_pair_score = combined_score
                    best_ext_idx = idx

            if best_ext_idx != -1:
                used_existing_indices.add(best_ext_idx)
                total_score += best_pair_score

        # Normalize score against the maximum possible attributes
        return total_score / max_attributes if max_attributes > 0 else 0.0

    def _date_similarity(
        self,
        incoming: datetime,
        existing: datetime,
    ) -> float:

        incoming_date = incoming.date()
        existing_date = existing.date()

        if incoming_date == existing_date:
            return 1.0

        day_difference = abs((incoming_date - existing_date).days)

        if day_difference == 1:
            return 0.0

        return 0.0

    def _has_date_conflict(
        self,
        incoming: Event,
        existing: Event,
    ) -> bool:

        if incoming.event_date is None or existing.event_date is None:
            return False

        return incoming.event_date.date() != existing.event_date.date()

    # ---------------------------------------------------------
    # REPORTING PERIOD COMPARISON
    # ---------------------------------------------------------

    def _has_reporting_period_conflict(
        self,
        incoming: Event,
        existing: Event,
    ) -> bool:

        if incoming.reporting_period is None or existing.reporting_period is None:
            return False

        return self._normalize_text(incoming.reporting_period) != self._normalize_text(existing.reporting_period)

    # ---------------------------------------------------------
    # EVENT MERGING
    # ---------------------------------------------------------

    def _merge_events(self, existing: Event, incoming: Event) -> Event:
        """
        Merge information from a duplicate incoming event into the existing persistent event.
        Preserve the existing event_uid.
        """

        # Preserve existing participants and add new ones.
        participant_map = {
            (
                p["entity_id"],
                p["relationship"],
            ): p
            for p in existing.participants
        }

        for participant in incoming.participants:

            key = (
                participant["entity_id"],
                participant["relationship"],
            )

            participant_map[key] = participant

        existing.participants = list(participant_map.values())

        # # Merge attributes.
        # attribute_map = {
        #     (
        #         a["attribute_type"],
        #         a["name"],
        #     ): a
        #     for a in existing.attributes
        # }

        # for attribute in incoming.attributes:

        #     key = (
        #         attribute["attribute_type"],
        #         attribute["name"],
        #     )

        #     # Keep the existing value unless it is missing.
        #     if key not in attribute_map:
        #         attribute_map[key] = attribute

        # existing.attributes = list(attribute_map.values())

        # Fill missing information without replacing established facts.
        if existing.reporting_period is None:
            existing.reporting_period = incoming.reporting_period

        if existing.event_date is None:
            existing.event_date = incoming.event_date

        elif incoming.event_date is not None:
            if incoming.event_date < existing.event_date:
                existing.event_date = incoming.event_date

            else:
                return existing

        # if len(incoming.description) > len(existing.description):
        #     existing.description = incoming.description

        # if len(incoming.evidence) > len(existing.evidence):
        #     existing.evidence = incoming.evidence

        return existing

    @staticmethod
    def _normalize_text(text: str) -> str:
        if text is None:
            return ""
        return re.sub(r'\s+', ' ', str(text).lower().strip())
