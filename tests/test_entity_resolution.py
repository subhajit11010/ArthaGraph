# from src.market_intel.nlp.ticker_mapper import TickerMapper
from database.scripts.entity_db_creator import Entity
from src.market_intel.nlp.schema import RawEntitySchema
from src.market_intel.nlp.entity_resolution import EntityResolutionEngine


if __name__ == "__main__":
    entity_res_eng = EntityResolutionEngine()
    e1 = RawEntitySchema(
        entity_id="E1",
        mention="Brigade Enterprises",
        canonical_name="Brigade Enterprises",
        entity_type="company",
        ticker="BRIGADE",
        exchange=None,
        attributes={},
        evidence="Buy Brigade Enterprises at Rs 560-558; Stop Loss: Rs 540; Target: Rs 585-590",
    )
    e2 = RawEntitySchema(
        entity_id="E2",
        mention="Ceat",
        canonical_name="Ceat",
        entity_type="company",
        ticker="CEAT",
        exchange=None,
        attributes={},
        evidence="Buy Ceat at Rs 3551-3545; Stop Loss: Rs 3410; Target: Rs 3850-3860",
    )
    e3 = RawEntitySchema(
        entity_id="E3",
        mention="Honasa",
        canonical_name="Honasa",
        entity_type="company",
        ticker="HONASA",
        exchange=None,
        attributes={},
        evidence="Buy Honasa at Rs 495-490; Stop Loss: Rs 465; Target: Rs 555-560",
    )
    e4 = RawEntitySchema(
        entity_id="E4",
        mention="Hitesh Rathi",
        canonical_name="Hitesh Rathi",
        entity_type="analyst",
        ticker=None,
        exchange=None,
        attributes={},
        evidence="picked as the top stocks to buy by Hitesh Rathi, Technical Analyst (Equity & Derivatives) at Angel One",
    )
    e5 = RawEntitySchema(
        entity_id="E5",
        mention="Angel One",
        canonical_name="Angel One",
        entity_type="brokerage_firm",
        ticker=None,
        exchange=None,
        attributes={},
        evidence="Technical Analyst (Equity & Derivatives) at Angel One",
    )

    e1 = entity_res_eng.run(e1)
    e2 = entity_res_eng.run(e2)
    e3 = entity_res_eng.run(e3)
    e4 = entity_res_eng.run(e4)
    e5 = entity_res_eng.run(e5)

