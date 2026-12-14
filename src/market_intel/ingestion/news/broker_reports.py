import asyncio
import httpx
import logging
import re
import os
from typing import Any
from abc import abstractmethod
from dotenv import load_dotenv
from datetime import datetime, timezone
# from dateutil import parser as date_parser
# from email.utils import parsedate_to_datetime
from curl_cffi import requests as async_curl
from src.market_intel.ingestion.news.base import RawBrokerReportItem, BaseNewsConnector

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BaseBrokerProvider(BaseNewsConnector):
    """Interface for all broker report ingestion connectors"""
    def __init__(self, source_name):
        super().__init__(source_name=source_name)

    @abstractmethod
    async def fetch(self) -> list[RawBrokerReportItem]:
        """Fetch raw broker reports from the underlying source."""
        raise NotImplementedError

    @staticmethod
    def _parse_date(date_str: str | None) -> datetime | None:
        if not date_str:
            return None
        try:
            if re.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$", date_str):
                dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            elif re.match(r"^\d{4}-\d{2}-\d{2}", date_str):
                dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt
        
        except ValueError as err:
            logger.warning("Encountered error during datetime parsing of %s: %s", date_str, err)
            return None

class FMPBrokerReportProvider(BaseBrokerProvider):
    """Ingests analyst upgrades, downgrades, and price target feeds from FMP API.""" # 250 requests per day
    ENDPOINT = "https://financialmodelingprep.com/stable/fmp-articles"

    def __init__(self, 
                 api_key: str,
                 source_name: str = "FMP_Broker_Feed", 
                 page: int = 0,
                 timeout: float = 12.0) -> None:
        
        super().__init__(source_name=source_name)
        self.api_key = api_key
        self.page = page
        self.timeout = timeout

    async def fetch(self) -> list[RawBrokerReportItem]:
        params = {"page": self.page, "apikey": self.api_key}
        reports: list[RawBrokerReportItem] = []

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                res = await client.get(self.ENDPOINT, params=params)
                if res.status_code != 200:
                    logger.error("FMP API returned HTTP status %s", res.status_code)
                    return []

                data = res.json()
                for item in data:
                    broker = item.get("author") or "Unknown Broker"
                    symbol = item.get("tickers")
                    title = item.get("title", "")
                    url = item.get("link", "")

                    reports.append(
                        RawBrokerReportItem(
                            source=self.source_name,
                            broker_name=broker,
                            title=title,
                            url=url,
                            published_at=self._parse_date(item["date"]),
                            source_report_id=str(item.get("id")) if item.get("id") else None,
                            ticker=symbol,
                            exchange=item.get("exchange") if item.get("exchange") else None,
                            content=item.get("content"),
                            content_type="html"
                        )
                    )
            except Exception as exc:
                logger.error("Error fetching broker reports from FMP: %s", exc)

        return reports
                    

class FinnhubRecommendationProvider(BaseBrokerProvider):
    """Ingests analyst recommendation revisions from Finnhub API."""
    ENDPOINT = "https://finnhub.io/api/v1/stock/recommendation"

    def __init__(
        self,
        api_key: str,
        symbol: str,
        source_name: str = "Finnhub_Recommendations",
        timeout: float = 12.0,
    ) -> None:
        super().__init__(source_name=source_name)
        self.api_key = api_key
        self.symbol = symbol
        self.timeout = timeout

    async def fetch(self)->list[RawBrokerReportItem]:
        params = {"symbol": self.symbol, "token": self.api_key}
        reports: list[RawBrokerReportItem] = []

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                res = await client.get(self.ENDPOINT, params=params)
                if res.status_code != 200:
                    logger.error("Finnhub API returned status %s", res.status_code)
                    return []

                data = res.json()
                for item in data:
                    broker = item.get("source") or "Institutional Analyst"
                    buy_recomm = str(item.get("buy"))
                    sell_recomm = str(item.get("sell"))
                    hold_recomm = str(item.get("hold"))
                    strongBuy_recomm = str(item.get("strongBuy"))
                    strongSell_recomm = str(item.get("strongSell"))
                    period = item.get("period")

                    title = f"[{self.symbol}]: Recommendations: Buy -> {buy_recomm}, Sell -> {sell_recomm}, Hold -> {hold_recomm}, Strong Buy -> {strongBuy_recomm}, Strong Sell -> {strongSell_recomm}"

                    reports.append(
                        RawBrokerReportItem(
                            source=self.source_name,
                            broker_name=broker,
                            title=title,
                            published_at=self._parse_date(period),
                            ticker=self.symbol,
                            content=title,
                            content_type="text/plain"
                        )
                    )
            except Exception as exc:
                logger.error("Error executing Finnhub recommendation fetch: %s", exc)

        return reports


class BrokerReportEngine(BaseNewsConnector):
    """Orchestrator collecting research reports concurrently across configured providers."""

    def __init__(
        self,
        providers: list[BaseBrokerProvider],
        source_name: str = "BrokerReportEngine",
    ) -> None:
        super().__init__(source_name=source_name)
        self.providers = providers

    async def fetch(self) -> list[RawBrokerReportItem]: # type: ignore[override]
        """Concurrently fetch from all underlying broker providers."""
        tasks = [provider.fetch() for provider in self.providers]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_reports: list[RawBrokerReportItem] = []
        for res in results:
            if isinstance(res, Exception):
                logger.error("Broker provider execution failed: %s", res)
            elif isinstance(res, list):
                all_reports.extend(res)

        return all_reports


if __name__ == "__main__":
    # Example instantiation showcasing local testing setup
    async def main() -> None:
        # Mock/Dummy provider usage
        
        fmp_provider = FMPBrokerReportProvider(api_key=os.getenv("FMP_API_KEY"))
        finnhub_provider = FinnhubRecommendationProvider(api_key=os.getenv("FINNHUB_API_KEY"), symbol="NIBL")

        engine = BrokerReportEngine(providers=[finnhub_provider])
        
        logger.info("Executing broker report ingestion batch...")
        reports = await engine.fetch()
        logger.info("Fetched %d raw broker reports.", len(reports))

        for r in reports[:3]:
            print(r, "\n")

    asyncio.run(main())