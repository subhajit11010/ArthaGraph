import asyncio
from typing import Any
import os
import logging
from dotenv import load_dotenv

from src.market_intel.ingestion.news.news_site_scraper_engine import FinancialNewsScraperForAntibotSites, FinancialNewsScraperForNormalSites
from src.market_intel.ingestion.browser_worker.client.browser_client import BrowserClient
from src.market_intel.ingestion.scheduler.job_registry import JobRegistry, IngestionJobConfig
from src.market_intel.ingestion.news.rss import RSSConnector
from src.market_intel.ingestion.news.news_api import NewsAPIConnector
from src.market_intel.ingestion.news.broker_reports import BrokerReportEngine, FMPBrokerReportProvider, FinnhubRecommendationProvider
from src.market_intel.ingestion.news.exchange_announcements import ExchangeAnnouncementsEngine, NSEIndiaAdapter, SECEdgarAdapter
from src.market_intel.ingestion.news.services.endpoint_checkpoint_store import EndpointCheckpointStore


logger = logging.getLogger(__name__)

class JobRegistration:
    def __init__(self, antibot_sites_scraper: FinancialNewsScraperForAntibotSites | None = None, browser_client: BrowserClient | None = None,):
        load_dotenv()

        self._browser_client = browser_client
        self.antibot_sites_scraper = antibot_sites_scraper

        self.normal_sites_scraper = FinancialNewsScraperForNormalSites()
        self.rss_connector = RSSConnector("rss", "https://news.google.com/rss/search?q=Adani+Ports+and+SEZ&hl=en-IN&gl=IN&ceid=IN%3Aen") # Initially I'm passing just this url
        self.newsapi_connector = NewsAPIConnector(source_name="newsapi", query="Indian Stock Market", api_key=os.getenv("NEWSAPI_API_KEY"))
        self.fmp_provider = FMPBrokerReportProvider(api_key=os.getenv("FMP_API_KEY"))
        self.finnhub_provider = FinnhubRecommendationProvider(api_key=os.getenv("FINNHUB_API_KEY"), symbol="TCS")
        self.broker_reports_engine = BrokerReportEngine(providers=[self.fmp_provider, self.finnhub_provider])
        self.nse_india_connector = NSEIndiaAdapter()
        self.sec_edgar_connector = SECEdgarAdapter(
            cik_list=["0000006201", "0000320193"],
            user_agent="ArthaGraph dev@example.com",
        )
        self.exchange_ann_engine = ExchangeAnnouncementsEngine(adapters=[self.nse_india_connector, self.sec_edgar_connector])

        self.endpoint_checkpoints = EndpointCheckpointStore()


    @classmethod
    async def create(cls, base_url: str = "http://127.0.0.1:8765", timeout: float = 45.0) -> "JobRegistration":
        # async with BrowserClient() as client:
        client = BrowserClient(base_url=base_url, timeout=timeout)
        await client.__aenter__()
        try:
            health = await client.health_check()
            if not health:
                raise RuntimeError("Browser worker is unavailable.")

            print("Browser worker status:", health)
            scraper = FinancialNewsScraperForAntibotSites(worker=client)
            return cls(antibot_sites_scraper=scraper, browser_client = client)

        except Exception:
            await client.__aexit__(None, None, None)
            raise

    async def aclose(self) -> None:
        if self._browser_client is not None:
            await self._browser_client.__aexit__(None, None, None)
            self._browser_client = None

    async def run_antibot_scraping(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_businessstandard())
        results.append(await self.antibot_sites_scraper.scrape_constructionweek())
        results.append(await self.antibot_sites_scraper.scrape_economictimes())
        results.append(await self.antibot_sites_scraper.scrape_energeticaindia())
        results.append(await self.antibot_sites_scraper.scrape_ndtvprofit())
        results.append(await self.antibot_sites_scraper.scrape_newsbytesapp())
        results.append(await self.antibot_sites_scraper.scrape_seekingalpha(checkpoint=self.endpoint_checkpoints))

        return results

    async def run_antibot_scraping_businessstandard(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_businessstandard())
        return results

    async def run_antibot_scraping_constructionweek(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_constructionweek())
        return results

    async def run_antibot_scraping_economictimes(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_economictimes(checkpoint=self.endpoint_checkpoints))
        return results

    async def run_antibot_scraping_energeticaindia(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_energeticaindia(checkpoint=self.endpoint_checkpoints))
        return results

    async def run_antibot_scraping_ndtvprofit(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_ndtvprofit())
        return results

    async def run_antibot_scraping_newsbytesapp(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_newsbytesapp())
        return results

    

    async def run_normal_scraping(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_businessupturn())
        results.append(await self.normal_sites_scraper.scrape_kalkine(limit_per_endpoint=8))
        results.append(await self.normal_sites_scraper.scrape_cnbctv())
        results.append(await self.normal_sites_scraper.scrape_equitybulls())
        results.append(await self.normal_sites_scraper.scrape_hdfcsky())
        results.append(await self.normal_sites_scraper.scrape_indiatimes())
        results.append(await self.normal_sites_scraper.scrape_larsentourbo())
        results.append(await self.normal_sites_scraper.scrape_marketsmojo())
        results.append(await self.normal_sites_scraper.scrape_moneycontrol())
        results.append(await self.normal_sites_scraper.scrape_niftytrader())
        results.append(await self.normal_sites_scraper.scrape_powerpeakdigest())
        results.append(await self.normal_sites_scraper.scrape_sahi())
        results.append(await self.normal_sites_scraper.scrape_simplywallstreet())
        results.append(await self.normal_sites_scraper.scrape_tradingview())
        results.append(await self.normal_sites_scraper.scrape_univest())
        results.append(await self.normal_sites_scraper.scrape_upstox())
        results.append(await self.normal_sites_scraper.scrape_whalesbook())
        results.append(await self.normal_sites_scraper.scrape_zeebiz())

        return results

    async def run_normal_scraping_businessupturn(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_businessupturn(checkpoint=self.endpoint_checkpoints))
        return results

    async def run_normal_scraping_kalkine(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_kalkine(limit_per_endpoint=8, checkpoint=self.endpoint_checkpoints))
        return results

    async def run_normal_scraping_cnbctv(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_cnbctv())
        return results

    async def run_normal_scraping_equitybulls(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_equitybulls(checkpoint=self.endpoint_checkpoints))
        return results

    async def run_normal_scraping_hdfcsky(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_hdfcsky())
        return results

    async def run_normal_scraping_indiatimes(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_indiatimes())
        return results

    async def run_normal_scraping_larsentourbo(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_larsentourbo())
        return results

    async def run_normal_scraping_marketsmojo(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_marketsmojo())
        return results

    async def run_normal_scraping_moneycontrol(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_moneycontrol())
        return results

    async def run_normal_scraping_niftytrader(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_niftytrader())
        return results

    async def run_normal_scraping_powerpeakdigest(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_powerpeakdigest())
        return results

    async def run_normal_scraping_sahi(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_sahi())
        return results

    async def run_normal_scraping_simplywallstreet(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_simplywallstreet())
        return results

    async def run_normal_scraping_tradingview(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_tradingview())
        return results

    async def run_normal_scraping_univest(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_univest())
        return results

    async def run_normal_scraping_upstox(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_upstox())
        return results

    async def run_normal_scraping_whalesbook(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_whalesbook(checkpoint=self.endpoint_checkpoints))
        return results

    async def run_normal_scraping_seekingalpha(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.antibot_sites_scraper.scrape_seekingalpha(checkpoint=self.endpoint_checkpoints))
        return results
    
    async def run_normal_scraping_zeebiz(self) -> list[Any]:
        results: list[Any] = []
        results.append(await self.normal_sites_scraper.scrape_zeebiz())
        return results

    async def run_rss_job(self) -> list[Any]:
        results = await self.rss_connector.fetch()
        return results

    async def run_newsapi_job(self) -> list[Any]:
        results = await self.newsapi_connector.fetch()
        return results

    async def run_broker_reports_job(self) -> list[Any]:
        results = await self.broker_reports_engine.fetch()
        return results

    async def run_exchange_ann_job(self) -> list[Any]:
        results = await self.exchange_ann_engine.fetch()
        return results

    async def register_ingestion_jobs(self, registry: JobRegistry):

        normal_scraping_jobs = [
            ("businessupturn", self.run_normal_scraping_businessupturn),
            ("kalkine", self.run_normal_scraping_kalkine),
            ("cnbctv", self.run_normal_scraping_cnbctv),
            ("equitybulls", self.run_normal_scraping_equitybulls),
            ("hdfcsky", self.run_normal_scraping_hdfcsky),
            ("indiatimes", self.run_normal_scraping_indiatimes),
            ("larsentourbo", self.run_normal_scraping_larsentourbo),
            ("marketsmojo", self.run_normal_scraping_marketsmojo),
            ("moneycontrol", self.run_normal_scraping_moneycontrol),
            ("niftytrader", self.run_normal_scraping_niftytrader),
            ("powerpeakdigest", self.run_normal_scraping_powerpeakdigest),
            ("sahi", self.run_normal_scraping_sahi),
            ("simplywallstreet", self.run_normal_scraping_simplywallstreet),
            ("tradingview", self.run_normal_scraping_tradingview),
            ("univest", self.run_normal_scraping_univest),
            ("upstox", self.run_normal_scraping_upstox),
            ("whalesbook", self.run_normal_scraping_whalesbook),
            ("zeebiz", self.run_normal_scraping_zeebiz),
            ("seekingalpha", self.run_normal_scraping_seekingalpha)
        ]

        antibot_scraping_jobs = [
            ("businessstandard", self.run_antibot_scraping_businessstandard),
            ("constructionweek", self.run_antibot_scraping_constructionweek),
            ("economictimes", self.run_antibot_scraping_economictimes),
            ("energeticaindia", self.run_antibot_scraping_energeticaindia),
            ("ndtvprofit", self.run_antibot_scraping_ndtvprofit),
            ("newsbytesapp", self.run_antibot_scraping_newsbytesapp)
        ]

        registry.register(
            config=IngestionJobConfig(
                name="rss_ingestion",
                interval_seconds=120,
                enabled=True,
                run_immediately=True,
                priority=3,
                max_retries=2,
                retry_delay_seconds=5,
                timeout_seconds=15
            ),
            function=self.run_rss_job
        )

        registry.register(
            config=IngestionJobConfig(
                name="newsapi_ingestion",
                interval_seconds=120,
                enabled=True,
                run_immediately=True,
                priority=2,
                max_retries=2,
                retry_delay_seconds=5,
                timeout_seconds=10
            ),
            function=self.run_newsapi_job
        )

        registry.register(
            config=IngestionJobConfig(
                name="broker_reports_ingestion",
                interval_seconds=120,
                enabled=True,
                run_immediately=False,
                priority=1,
                max_retries=2,
                retry_delay_seconds=5,
                timeout_seconds=12
            ),
            function=self.run_broker_reports_job
        )

        registry.register(
            config=IngestionJobConfig(
                name="exchange_ann_ingestion",
                interval_seconds=120,
                enabled=False,
                run_immediately=False,
                priority=1,
                max_retries=2,
                retry_delay_seconds=5,
                timeout_seconds=12
            ),
            function=self.run_exchange_ann_job
        )

        for idx, (site_name, job_fn) in enumerate(normal_scraping_jobs):
            need_extra_timeout = site_name == "equitybulls" or site_name == "kalkine" or site_name == 'whalesbook' or site_name == "seekingalpha"
            timeout = 300 if need_extra_timeout else 210
            interval = (360 if need_extra_timeout else 300) + (idx * 30)
            registry.register(
                config=IngestionJobConfig(
                    name=f"normal_scraping_{site_name}_ingestion",
                    interval_seconds=interval,
                    enabled=True,
                    run_immediately = (idx == 0),
                    priority=2,
                    max_retries=2,
                    retry_delay_seconds=10,
                    timeout_seconds=timeout
                ),
                function=job_fn
            )

        for idx, (site_name, job_fn) in enumerate(antibot_scraping_jobs):
            need_extra_timeout = site_name == "energeticaindia" or site_name == "economictimes"
            timeout = 700 if need_extra_timeout else 420
            interval = (360 if need_extra_timeout else 300) + (idx * 60)
            registry.register(
                config=IngestionJobConfig(
                    name=f"antibot_scraping_{site_name}_ingestion",
                    interval_seconds=interval,
                    enabled=True,
                    run_immediately = (idx == 0),
                    priority=3,
                    max_retries=2,
                    retry_delay_seconds=15,
                    timeout_seconds=timeout
                ),
                function=job_fn
            )
