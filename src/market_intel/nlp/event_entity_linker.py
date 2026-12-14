
# from database.scripts.event_db_creator import EventDatabase, Event
from src.market_intel.nlp.schema import RawEventSchema




class EventEntityLinker:
    def __init__(self):
        self.mod_name = "event_entity_linker_engine"

    def run(self, temp_id: str, entity_uid: str, event: RawEventSchema) -> RawEventSchema: # It must give the corresponding entity_uid
        """
            It will make each of the participant's temp id mapped to the exact entity uid in the Raw Event Schema
        """
        for p in event.participants:
            if(p.entity_id == temp_id):
                p.entity_id = entity_uid

        return event