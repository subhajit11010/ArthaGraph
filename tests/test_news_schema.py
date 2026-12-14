import asyncio
import os
import time
from dotenv import load_dotenv

from src.market_intel.news.schema import IngestedItem, NormalizedItem
from src.market_intel.ingestion.news.rss import RSSConnector
from src.market_intel.ingestion.news.news_api import NewsAPIConnector
from src.market_intel.ingestion.news.exchange_announcements import ExchangeAnnouncementsEngine, NSEIndiaAdapter
from src.market_intel.ingestion.news.broker_reports import FMPBrokerReportProvider, FinnhubRecommendationProvider, BrokerReportEngine
from src.market_intel.news.adapters import adapt_exchange_announcement, adapt_rss_item, adapt_broker_report, adapt_newsapi_article
from src.market_intel.news.normalize import NormalizationEngine
from src.market_intel.news.deduplicate import DeduplicationEngine
from src.market_intel.news.language import LangDetector



load_dotenv()

async def main():
    api_key = os.getenv("NEWSAPI_API_KEY")
    connector = NewsAPIConnector(
        api_key=api_key,
        query="Reliance Industries",
            source_name="NewsAPI-Macro",
    )

    rss = RSSConnector(
        source_name="RSS News",
        feed_url=(
            "https://news.google.com/rss/search?q=Adani+Ports+and+SEZ&hl=en-IN&gl=IN&ceid=IN%3Aen"
            
        ),
    )

    nse_adapter = NSEIndiaAdapter()
    engine = ExchangeAnnouncementsEngine(
        adapters=[nse_adapter]
    )
    fmp_provider = FMPBrokerReportProvider(api_key=os.getenv("FMP_API_KEY"))
    finnhub_provider = FinnhubRecommendationProvider(api_key=os.getenv("FINNHUB_API_KEY"), symbol="INFY")
    
    engine = BrokerReportEngine(providers=[finnhub_provider])

    articles = await rss.fetch()

    for article in articles:
        # item = IngestedItem(
        #     source=article.source,
        #     item_type="exchange_announcement",
        #     title=article.title,
        #     content=article.content,
        #     published_at=article.published_at,
        #     received_at=article.received_at,
        #     metadata={
        #         "source_filing_id": article.source_filing_id,
        #         "document_url": article.document_url,
        #         "file_type": article.file_type,
        #         "ticker": article.ticker,
        #         "company_name": article.company_name
        #     }
        # )
        item = adapt_rss_item(article)

        print("Normalization Starting..")
        st = time.time()

        normalizer = NormalizationEngine()
        item = normalizer.run(item)

        ft = time.time()
        print("Normalization Finished..")
        print("Normalization took ", (ft-st) , "seconds\n")

        dedup_engine = DeduplicationEngine()
        item = await dedup_engine.run(item)

        lang_detector = LangDetector()
        if item:
            item.language = lang_detector.detect_language(item.title)

        if item:
            print(item.model_dump_json(indent=2))
            print("-" * 60)

        


if __name__ == "__main__":
    asyncio.run(main())