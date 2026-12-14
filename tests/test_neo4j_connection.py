import asyncio
from datetime import datetime, timezone

from database.scripts.entity_db_creator import Entity, EntityDatabase
from database.scripts.event_db_creator import Event, EventDatabase
from src.market_intel.nlp.entity_event_relationship_extraction import EntityEventRelationshipExtractor
from src.market_intel.nlp.entity_resolution import EntityResolutionEngine
from src.market_intel.nlp.event_resolution import EventResolutionEngine
from src.market_intel.nlp.event_entity_linker import EventEntityLinker
from src.market_intel.nlp.schema import RawEntitySchema, RawEventSchema
from src.market_intel.utils.event_mapper import PolarityAwareEventMapper
from src.market_intel.agents.sentence_sim_v1 import SentenceSimilarityModelSmall

from src.market_intel.graph.config import Neo4jConfig
from src.market_intel.graph.connection import Neo4jConnection
from src.market_intel.graph.graph_projector import GraphProjector
from src.market_intel.graph.entities.entity_label_mapper import EntityLabelMapper
from src.market_intel.graph.relationships.relationship_mapper import RelationshipMapper
from src.market_intel.graph.relationships.relationship_registry import RelationshipRegistry
from src.market_intel.graph.relationships.projection_registry import ProjectionRegistry

async def main():
    config = Neo4jConfig.from_env()
    
    connection = Neo4jConnection(
        uri=config.uri,
        username=config.username,
        password=config.password,
        database=config.database,
        max_connection_pool_size=config.max_connection_pool_size,
    )
    await connection.connect()
    try:
        sent_sim_model_name = "sentence-transformers/all-MiniLM-L6-v2"
        sent_sim_model = SentenceSimilarityModelSmall(model_name=sent_sim_model_name)
        ent_evt_extractor = EntityEventRelationshipExtractor()
        event_res_engine = EventResolutionEngine(sent_sim_model=sent_sim_model)
        entity_res_engine = await EntityResolutionEngine.create()
        evt_ent_linker = EventEntityLinker()    
        event_mapper = PolarityAwareEventMapper(model=sent_sim_model)

        content = """
            Several stocks are expected to remain in focus on Friday, December 11, following key corporate announcements, order wins, business expansion plans, fundraising activities, stake sales and regulatory developments. Stocks to watch today NLC India: NLC India Renewables Limited (NIRL) bags a 1,000 MW solar project with a 660 MW/2,640 MWh battery energy storage system (BESS) in Rajasthan. DCB Bank: Aditya Birla Sun Life Insurance proposes a Rs 250 crore investment through preferential allotment of approximately 1.13 crore equity shares at Rs 220.53 per share. Om Power: Receives a Rs 73.18 crore order for NTPC's 600 MW Bhuj solar project. Carborundum Universal: Proposes a partnership with Germany-based Infineon. Embassy Developments: Promoter and Director Jitendra Virwani acquires 5.56 lakh equity shares. Midwest Energy: To inaugurate its subsidiary's rare earth permanent magnet manufacturing facility on December 14. Rossell Techsys: Receives an order worth $6.7 million from an overseas customer. Lupin: Subsidiary agrees to settle US generic drug antitrust litigation for $30 million, subject to court approval. Milky Mist: Approves in-principle acquisition of 30 acres in Tamil Nadu. Plans to invest Rs 675 crore in capacity expansion and Rs 250 crore in a greenfield project at Baramati. Arvind Fashions: Receives credit rating upgrades from CARE Ratings. Sancode Technologies: Receives a grant of Rs 48.21 crore for its outsourced semiconductor assembly and testing (OSAT) project in Odisha. Godfrey Phillips India: Secures a second tranche of Rs 120 crore towards insurance claim recovery following a fire at a third-party tobacco processing and warehouse facility in Prakasam. Gland Pharma: Secures USFDA approval for an additional formulation drug manufacturing site and a related product application. Greaves Cotton: Greaves Electric Mobility reports 106% YoY revenue growth and 116% growth in electric two-wheeler sales, alongside expansion plans in Nepal and Sri Lanka. Oricon Enterprises: Board approves a proposal to buy back up to 2.75 crore equity shares at Rs 61 per share. Bharat Dynamics: Reportedly in discussions regarding a potential defence export deal with Chile involving the BrahMos missile system. KP Green Engineering: KP Group installs Gujarat's first 5.3 MW wind turbine. Hazoor Multi Projects: Secures a Rs 132.80 crore toll collection contract from the National Highways Authority of India (NHAI). Signature Global: Secures approximately 190 acres in West Delhi involving Rs 1,284 crore and a 474.66-acre project in Raigad. PTC Industries: Installs a 5,000 TPA Electron Beam Cold Hearth Remelting (EBCHR) furnace, expanding its titanium recycling capabilities. TVS Motor: Enters Moto2 through the acquisition of a 50% stake in REDS S.r.l. for €1.2 million. Ethos: Expands its luxury retail presence with a new boutique in Patna. Oriental Hotels: Merger with Indian Hotels Company (IHCL) expected by FY28, alongside improvements in margins and average room rates. Rain Industries: BTX production capacity is expected to increase approximately 273% through an acquisition. Encube Ethicals: ENAM's Nemish Shah acquires a 1% stake in the company. Network People Services Technologies: Receives a Rs 109 crore order from Sahakar Sarathi for a centralised payment switching platform. Tata Group stocks: Tata Sons responds to the Reserve Bank of India regarding its IPO plan ahead of the December 11 deadline. Heritage Foods: Expands paneer manufacturing capacity with a new facility adding 34 metric tonnes per day, with an estimated revenue potential of Rs 280 crore. Adani Green Energy: Secures 410 MW power purchase agreements (PPAs) with Powerpulse Trading Solutions. Praj Industries: Signs an MoU with JK India eAgriTech's green energy arm, UPHEMA Private Limited, to develop compressed biogas (CBG) plants through a joint venture. Walchandnagar Industries: Signs an MoU with US-based Timken Gears' Philadelphia Gear to explore strategic collaboration for future Indian Navy programmes. Prostarm Info Systems: Reserves C4V's lithium iron phosphate (LFP) cell technology for 2 GWh capacity, involving a $2 million reservation fee. Mangal Credit and Fincorp: To open three new branches in Gujarat at Jetpur, Botad and Jamnagar during December 11–12. SAIL: The central government will exercise the entire greenshoe option in its ongoing offer for sale (OFS). Info Edge: Completes the sale of its entire 14.18% stake in Medcords Healthcare Solutions through its wholly owned subsidiary. Godawari Power and Ispat: Approves an additional Rs 27.60 crore investment in Solarcraft, taking its total commitment to Rs 53.60 crore for 73 MW solar power. Amic Forging: Board to consider fundraising through equity shares or warrants via a rights issue, preferential issue or qualified institutional placement (QIP) on December 15. ONGC: Step-down wholly owned subsidiary Petro Carabobo Ganga B.V. incorporates OVIO PCB B.V. in the Netherlands for energy business value chains. National Peroxide: To shut its Kalyan manufacturing plant from December 11 for maintenance, resulting in an expected production shortfall of 6,800 metric tonnes without affecting supplies. Dynamatic Technologies: Reports a ransomware attack on its IT assets. Affected systems have been isolated, while business operations continue without disruption. Minda Corporation: Approves Rs 97 crore investment in two manufacturing facilities in Madhya Pradesh and Uttar Pradesh, alongside a Rs 30 crore infusion into joint venture Spark Minda Toyodenso. Balkrishna Industries: Fixes the record date for redemption of commercial papers worth Rs 200 crore. Apollo Hospitals: Remains in focus over its reported Rs 8,600 crore expansion plans. KFin Technologies: NCLT Mumbai admits a composite scheme involving WebileApps (India), Hexagram Fintech and WebileApps Technology Services. Satin Creditcare Network: Allots 27,900 non-convertible debentures (NCDs) worth Rs 279 crore. KPI Green Energy: Announces a Rs 362.13 crore preferential issue and warrant issuance plan. Delta Corp: The board of its Sri Lanka-based step-down wholly owned subsidiary, Delta Hotel Lanka, approves the voluntary winding up of the entity. India Glycols: Files a commercial suit before the Delhi High Court against New India Assurance Company to recover Rs 94.80 crore. Bal Pharma: Clarifies that the estimated cost of Phase I of its greenfield project at Kadechur KIADB Industrial Area is Rs 30 crore. Meesho: Appoints Sidharth Ananthakrishnan as Chief Human Resources Officer. Meanwhile, Peak XV Partners and Elevation Capital V sell 7 crore shares, representing a 1.51% stake, for Rs 1,865.57 crore. Union Bank of India: Issues infrastructure and affordable housing bonds worth Rs 7,000 crore. ICICI Bank: Prices senior unsecured floating rate notes worth $60 million. Mphasis: BCP Topco IX sells 2.3 crore shares, representing an 11.85% equity stake, for Rs 5,544.64 crore. NBFC stocks: RBI proposes stricter fit-and-proper norms for shareholders and acquirers of non-banking financial companies. Groww: Peak XV Partners and Sequoia Capital sell 10 crore shares, representing a 1.6% equity stake, for Rs 2,313 crore. Electronics Mart India: Opens a new Bajaj Electronics retail store in Kolkata. AU Small Finance Bank: Completes its largest-ever equity fundraising through a Rs 6,000 crore QIP at Rs 960 per share. NTPC Green Energy: Appoints Sarit Maheshwari as Managing Director and Nagendra Kumar Mishra as Chief Financial Officer. Raymond: Circuit filter revised from 10% to 5%. HEG: Circuit filter revised from 5% to 20%. Disclaimer: This article is for informational purposes only and does not constitute investment advice or a recommendation to buy, sell or hold any securities. Investors are advised to consult their financial advisors before making any investment decisions.
        """

        entity_mapper = EntityLabelMapper()
        print("entity_mapper done..")
        relat_mapper = RelationshipMapper(driver=connection._driver, database=config.database)
        print("relat_mapper done..")
        relat_reg = RelationshipRegistry(yaml_file_name="relationship_types.yaml")
        print("relat_regv done..")
        proj_reg = ProjectionRegistry(relationship_registry=relat_reg, config_path="graph_relationships.yaml")
        print("proj_reg done..")
        gr_prj = GraphProjector(connection=connection, entity_mapper=entity_mapper,projection_registry=proj_reg, relationship_mapper=relat_mapper)
        print("graph proj done..")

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

        entity_types_map = {e.entity_uid: e.entity_type for e in fin_ent_list}
        for evt in evt_list:
            print(f"Resolving Event with temp id: {evt.event_id}...\n")
            fin_evt = await event_res_engine.run(evt, news_id, news_published_at, event_mapper)
            fin_evt_list.append(fin_evt)
        
        # async with connection.session() as session:
        #     result = await session.run(
        #         "RETURN 'Neo4j connection successful' AS message"
        #     )

        #     record = await result.single()
        #     print(record["message"])
        print("starting to run graph projection..")
        stats = await gr_prj.project_entities_and_events(events=fin_evt_list, entities=fin_ent_list, entity_types_map=entity_types_map)
        print(stats)

    except Exception as e:
            print(f"Error Occured: {e}")

    finally:
        await connection.close()


if __name__ == "__main__":
    asyncio.run(main())
