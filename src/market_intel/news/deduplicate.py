"""
Level 1 — Exact document identity

Check whether the canonical URL or source-native document ID has already been seen.

Example: the same article arrives through Google News RSS and Mint RSS, both linking to the same publisher URL.
Implement first

Level 2 — Exact content matching

Compute a hash of normalized article content. If two records have the same content hash, they are exact-content duplicates even if their URLs differ.

Example: two feeds link to different tracking URLs, but the extracted article text is identical.
Implement next

Level 3 — Near-duplicate detection

Compare similar headlines and article text using techniques such as token similarity, SimHash, MinHash or embeddings.

Example: a publisher slightly edits a headline, or several publishers reproduce the same press release.
Implement later
Similarity should identify candidates for review or clustering, not automatically delete every similar article.

"""

from market_intel.storage.scripts.news_obj_store import NewsObjStore
from src.market_intel.news.schema import NormalizedItem
from src.market_intel.utils.hash import create_text_hash
import logging
logger = logging.getLogger(__name__)



class DeduplicationEngine:
    """
        This engine is responsible for creating the hash for content of each incoming item and comparing it with the already existing hash of items and removal of duplicates
    """

    def __init__(self, news_obj_store_name: str = "news_obj_store.db"):

        self.news_obj_store_name = news_obj_store_name
        self.news_obj_store = NewsObjStore(news_obj_store_name)

    async def run(self, record: NormalizedItem) -> NormalizedItem | None:
        """ this will either insert the record into the persistant db or if duplicate will be dropped"""
        hash = create_text_hash(record.content or record.title or "")
        record.content_hash = hash
        
        if not await self.news_obj_store.exist_url(record.url) and not await self.news_obj_store.exist_content_hash(hash=hash):
            try:
                await self.news_obj_store.upsert_record(record=record)
                print("Successfully inserted the normalized record into the persistant store..")
                return record
            except Exception as e:
                logger.error("Failed to insert record into the persistant store: %s", e)

        else:
            logger.warning("Record Already Exists..")

        
        
# if __name__ == "__main__":
#     engine = DeduplicationEngine()

#     sample_record = NormalizedItem(
#         record_id="50894d59-30a2-4109-855a-3ca9ed9f8364",
#         source="RSS News: Univest",
#         source_type="news_article",
#         title="Jyoti Structures Q4 Results 2026: Date, Revenue, PAT & Analyst Outlook - Univest",
#         content= "Jyoti Structures Q4 Results 2026: Date, Revenue, PAT & Analyst Outlook    Univest",
#         content_hash=None,
#         url= "https://news.google.com/rss/articles/CBMimgFrfrbrbsaera",
#         language= None,
#         published_at= "2026-04-20T07:00:00Z",
#         received_at= "2026-10-26T06:16:38.371705Z",
#         metadata= {
#             "ingestion_method": "rss"
#         }
#     )

#     sample_record1 = NormalizedItem(
#             record_id="50894d59-30a2-4109-855a-3ca9ed9f8363",
#             source="RSS News: Univest",
#             source_type="news_article",
#             title="Jyoti Structures Q4 Results 2026: Date, Revenue, PAT & Analyst Outlook - Univest",
#             content= "Jyoti Structures Q4 Results 2026: Date, Revenue, PAT & Analyst Outlook    Unives",
#             content_hash=None,
#             url= "https://news.google.com/rss/articles/CBMimgF",
#             language= None,
#             published_at= "2026-04-20T07:00:00Z",
#             received_at= "2026-10-26T06:16:38.371705Z",
#             metadata= {
#                 "ingestion_method": "rss"
#             }
#         )
    
#     engine.run(sample_record)
#     engine.run(sample_record1)