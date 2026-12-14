from datetime import datetime, timezone
import re
import time
import dateparser
import spacy
from spacy.cli import download


from src.market_intel.nlp.schema import RawEventSchema

class EventDateExtractor:
    def __init__(self):
        try:
            self.nlp = spacy.load("en_core_web_sm")
        except OSError:
            print("Downloading language model...")
            download("en_core_web_sm")
            self.nlp = spacy.load("en_core_web_sm")

    def run(self, event: RawEventSchema, event_published_at: datetime) -> datetime | None:
        """
        Scans messy text, isolates buried date/time entities using spaCy NER,
        and resolves relative/absolute timestamps using dateparser.
        """
        if event.event_date is not None:
            return event.event_date
        
        results = []

        desc = event.description
        # Pre-normalization: 'after X days' mathematically reads as 'in X days' for dateparser
        normalized_desc = re.sub(r'\bafter\s+(\d+)', r'in \1', desc, flags=re.IGNORECASE)

        # Process text through the NLP pipeline
        doc = self.nlp(normalized_desc)

        # Define settings to anchor relative dates to right now
        parser_settings = {
            'PREFER_DATES_FROM': 'future',
            'RELATIVE_BASE': event_published_at,
            'RETURN_AS_TIMEZONE_AWARE': False
        }

        # spaCy tags date/time phrases as 'DATE' or 'TIME'
        for ent in doc.ents:
            if ent.label_ in ("DATE", "TIME"):
                date_phrase = ent.text

                # Parse the isolated chunk into a Python datetime object
                parsed_dt = dateparser.parse(date_phrase, settings=parser_settings)

                if parsed_dt:
                    results.append(parsed_dt)

        if len(results) == 0:
            return event.event_date
        
        earliest_date: datetime = results[0] ## here Im assuming that the earliest event datetime is actually the earliest datetime as inferred from the event itself
        for d in results:
            if d < earliest_date:
                earliest_date = d

        if earliest_date.tzinfo is None:
            earliest_date = earliest_date.replace(tzinfo=timezone.utc)

        earliest_date = earliest_date.astimezone(timezone.utc)
        # event.event_date = earliest_date

        return earliest_date


if __name__ == "__main__":
    engine = EventDateExtractor()
    evt1 = RawEventSchema(
        event_id="V1",
        event_type="buy_recommendation",
        description="Hitesh Rathi of Angel One issued a buy recommendation on Brigade Enterprises with a price band of Rs 560-558, stop loss of Rs 540, and target of Rs 585-590 yesterday.",
        participants=[
            {"entity_id": "E4", "role": "issuer", "relationship": "issued"},
            {
                "entity_id": "E5",
                "role": "issuer_organization",
                "relationship": "issued",
            },
            {
                "entity_id": "E1",
                "role": "recommended_stock",
                "relationship": "recommended",
            },
        ],
        attributes=[
            {
                "attribute_type": "financial_recommendation",
                "name": "recommendation",
                "value": "Buy",
            },
            {
                "attribute_type": "price_target",
                "name": "entry_price_range",
                "value": "Rs 560-558",
            },
            {
                "attribute_type": "price_target",
                "name": "stop_loss",
                "value": "Rs 540",
            },
            {
                "attribute_type": "price_target",
                "name": "target_price_range",
                "value": "Rs 585-590",
            },
        ],
        event_date=None,
        reporting_period=None,
        status="past",
        evidence="Buy Brigade Enterprises at Rs 560-558; Stop Loss: Rs 540; Target: Rs 585-590",
    )
    resolved_dt = engine.extract_datetime(evt1, datetime.now(timezone.utc))
    print(resolved_dt)
