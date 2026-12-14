import json
import os
import asyncio
import time
from typing import Any
from dotenv import load_dotenv

from src.market_intel.agents.browser_automation import BrowserAgentEngine
from src.market_intel.nlp.schema import RawEntitySchema, RawEventSchema, ExtractionResult
from src.market_intel.utils.parse_datetime import str_to_datetime
from src.market_intel.nlp.prompts.entity_event_relationship_prompt import ENTITY_EVENT_RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT
from .slm_engine import ColabSLMEngine
from src.market_intel.utils.load_taxonomy import load_taxonomy

load_dotenv(override=True)

SCHEMA_DICT = ExtractionResult.model_json_schema()


class EntityEventRelationshipExtractor():
    """ The extraction engine for the entities and events and the relationships """
    def __init__(self, chat_url: str = "https://chat.deepseek.com/"):
        
        self.COLAB_URL = os.getenv("COLAB_URL")
        self.API_SECRET = os.getenv("API_SECRET")
        self.system_prompt = ENTITY_EVENT_RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT
        self.entity_yaml = load_taxonomy("entity_types.yaml")
        self.event_yaml = load_taxonomy("event_types.yaml")
        self.relationship_yaml = load_taxonomy("relationship_types.yaml")
        self.attributes_yaml = load_taxonomy("attributes.yaml")
        self.chat_url = chat_url
        # self.engine = BrowserAgentEngine(headless=True)  # Set to True to run invisibly
        self.engine = ColabSLMEngine(base_url=self.COLAB_URL, api_key=self.API_SECRET)

    async def run(self, content: str = "") -> dict[str, list[Any]] | None:
        entity_list: list[RawEntitySchema] = []
        event_list: list[RawEventSchema] = []

        augmented_prompt = self.system_prompt.replace("{{ENTITY_TYPES_YAML}}", self.entity_yaml).replace("{{EVENT_TYPES_YAML}}", self.event_yaml).replace("{{RELATIONSHIP_TYPES_YAML}}", self.relationship_yaml).replace("{{ATTRIBUTES_YAML}}", self.attributes_yaml).replace("{{ARTICLE_CONTENT}}", content)

        # input_box = "textarea, div[contenteditable='true'], input[type='text']"
        # # web_search_div = "div[aria-pressed]"
        # message_bubbles = (  # Target container for the message text stream
        #     "div.message-content, div[class*='message']"
        # )

        # web_search_toggle_box = 'div.ds-toggle-button:has(span:text-is("Search"))'

        # try:
        #     print("Starting browser automation run...")
        #     await self.engine.start()
        #     result = await self.engine.query_chat(self.chat_url, augmented_prompt, input_box, message_bubbles, web_search_toggle_box)

        # finally:
        #     await self.engine.close()
        articles = [("a001", content)] # for now I'm wrapping this in a list but I will pass the contents one at a time in the run method. So I have to look into it later.
        try:
            tasks = [
                asyncio.create_task(self.engine.extract_article(aid, text, schema_dict=SCHEMA_DICT))
                for aid, text in articles
            ]
            for coro in asyncio.as_completed(tasks):
                result_dict = await coro
                if "error" in result_dict:
                    print(f"[ERROR] {result_dict['article_id']}: {result_dict['error']} | [RAW_OUTPUT]: {result_dict['raw_output']}")
                else:
                    # print(
                    #     f"[OK] {result['article_id']} | prompt_eval={result.get('prompt_eval_count')} "
                    #     f"| data={result['data']}"
                    # )

                    result = result_dict["data"]

        finally:
            await self.engine.close()

        print("\n--- Agent Final Output ---\n", result)

        # start_index = result.find('{')
        # if start_index != -1:
        #     result = result[start_index:]
        # else:
        #     return None

        # result_obj = json.loads(result)
        result_obj = result

        if(type(result_obj) == dict):
            for ent in result_obj["entities"]:
                if(type(ent) == dict):
                    entity_list.append(
                        RawEntitySchema(
                            entity_id=ent["entity_id"],
                            mention=ent["mention"],
                            canonical_name=ent["canonical_name"],
                            entity_type=ent["entity_type"],
                            ticker=ent["ticker"],
                            exchange=ent["exchange"],
                            attributes=ent["attributes"],
                            evidence=ent["evidence"]
                        )
                    )

            for ev in result_obj["events"]:
                if(type(ev) == dict):
                    event_list.append(
                        RawEventSchema(
                            event_id=ev["event_id"],
                            event_type=ev["event_type"],
                            description=ev["description"],
                            participants=ev["participants"],
                            attributes=ev["attributes"],
                            # event_date=str_to_datetime(ev["event_date"]),
                            event_date = ev["event_date"],
                            reporting_period=ev["reporting_period"],
                            status=ev["status"],
                            evidence=ev["evidence"]
                        )
                    )

        return {
            "entity_list": entity_list,
            "event_list": event_list
        }


if __name__ == "__main__":
    async def main() -> None:
        EERExtractor = EntityEventRelationshipExtractor()
        start_time = time.time()
        content = """
            RateGain Travel Technologies Limited has announced that it has secured a rupee term loan facility of up to ₹340 crore from HDFC Bank Limited. The facility agreement was executed on December 3, 2026, and the funds are intended for on-lending to RateGain Technologies Limited, UK, a wholly-owned subsidiary of the company. In connection with this loan facility, several wholly-owned subsidiaries of RateGain Travel have provided corporate guarantees. These subsidiaries include RateGain Technologies Inc., RateGain Adara Inc., and Sojern, Inc., alongside RateGain Technologies Limited, UK. The guarantees have been issued in favour of Catalyst Trusteeship Limited, which acts as the Security Trustee for the benefit of the lenders, with HDFC Bank Limited positioned as the Lenders’ Agent.According to the company, the promoter or promoter group does not have any interest in this transaction as the guarantees are provided by its wholly-owned subsidiaries. RateGain Travel Technologies Limited has stated that no adverse impact is foreseen as a result of these guarantees, as they are intended to secure the facility availed by the company. This development follows earlier disclosures made by RateGain on November 30, 2026, and December 4, 2026, pursuant to Regulation 30 read with Schedule III of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015. For further details, the company has attached a disclosure as Annexure-A, outlining the specifics required under the relevant regulations. The shares of RateGain Travel Technologies Limited are listed on the National Stock Exchange of India Limited under the ticker 'RATEGAIN' and on BSE Limited with the code '543417'

        """
        res = await EERExtractor.run(content=content)
        end_time = time.time()
        print(res)
        print(f"Elapsed Time: {end_time - start_time}s")
        # with open("./sample_EER_data.json", 'w') as f:
        #     json.dump(res, f, indent=4)

    asyncio.run(main())
