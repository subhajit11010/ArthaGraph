import asyncio
from datetime import datetime, timezone

from database.scripts.entity_db_creator import Entity, EntityDatabase
from database.scripts.event_db_creator import Event, EventDatabase
# from database.scripts.event_news_association_db import EventNewsAssociation
from src.market_intel.nlp.entity_event_relationship_extraction import EntityEventRelationshipExtractor
from src.market_intel.nlp.entity_resolution import EntityResolutionEngine
from src.market_intel.nlp.event_resolution import EventResolutionEngine
from src.market_intel.nlp.event_entity_linker import EventEntityLinker
from src.market_intel.nlp.schema import RawEntitySchema, RawEventSchema
from src.market_intel.utils.event_mapper import PolarityAwareEventMapper
from src.market_intel.agents.sentence_sim_v1 import SentenceSimilarityModelSmall



if __name__ == "__main__":

    async def main():
        sent_sim_model_name = "sentence-transformers/all-MiniLM-L6-v2"
        sent_sim_model = SentenceSimilarityModelSmall(model_name=sent_sim_model_name)
        ent_evt_extractor = EntityEventRelationshipExtractor()
        event_res_engine = EventResolutionEngine(sent_sim_model=sent_sim_model)
        entity_res_engine = await EntityResolutionEngine.create()
        evt_ent_linker = EventEntityLinker()    
        event_mapper = PolarityAwareEventMapper(model=sent_sim_model)

        content = """
            
        """

        extractor_res = await ent_evt_extractor.run(content=content)

        ent_list: list[RawEntitySchema] = extractor_res["entity_list"]
        evt_list: list[RawEventSchema] = extractor_res["event_list"]
        news_published_at = datetime(2026, 11, 14, 10, 30, tzinfo=timezone.utc)
        news_id = "E01"

        fin_ent_list: list[Entity] = []
        fin_evt_list: list[Event] = []
        for raw_ent in ent_list:
            ent_temp_id = raw_ent.entity_id
            ent = await entity_res_engine.run(raw_ent)
            fin_ent_list.append(ent)

            # linking the entity id to the event participant ids if exist
            for i, evt in enumerate(evt_list):
                evt_list[i] = evt_ent_linker.run(ent_temp_id, ent.entity_uid, evt)


        for evt in evt_list:
            print(f"Resolving Event with temp id: {evt.event_id}...\n")
            fin_evt = await event_res_engine.run(evt, news_id, news_published_at, event_mapper)
            fin_evt_list.append(fin_evt)

    
    asyncio.run(main())
