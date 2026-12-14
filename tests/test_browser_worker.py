import asyncio

from src.market_intel.ingestion.news.news_site_scraper_engine import FinancialNewsScraperForAntibotSites, FinancialNewsScraperForNormalSites
from src.market_intel.ingestion.browser_worker.client.browser_client import BrowserClient


async def main():
    
    # async with BrowserClient() as worker:
    #     scraper = FinancialNewsScraperForAntibotSites(worker=worker)
    #     health = await worker.health_check()
    #     print("Browser worker status:", health)

    #     # running the scraper methods for different sites
    #     news_data = await scraper.scrape_economictimes(
    #         limit_per_endpoint=1,
    #     )

    scraper_normal = FinancialNewsScraperForNormalSites()
    news_data = await scraper_normal.scrape_simplywallstreet(limit_per_endpoint=100)
    print(news_data)


if __name__ == "__main__":
    asyncio.run(main())