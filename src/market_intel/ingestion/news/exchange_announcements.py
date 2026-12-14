import asyncio
import httpx
import logging
from typing import Any
from abc import abstractmethod
from datetime import datetime, timezone
# from dateutil import parser as date_parser
# from email.utils import parsedate_to_datetime
from curl_cffi import requests as async_curl
from src.market_intel.ingestion.news.base import RawNewsItem, RawCompanyFilingsItem, BaseNewsConnector

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BaseExchangeAdapter(BaseNewsConnector):
    """Abstract Base Class for specific Exchange Data Connectors."""

    def __init__(self, source_name: str) -> None:
        super().__init__(source_name=source_name)

    @abstractmethod
    async def fetch(self) -> list[RawCompanyFilingsItem]:
        """Fetch and normalize exchange disclosures."""
        raise NotImplementedError
    
    @staticmethod
    def _parse_date(date_str: str | None) -> datetime | None:
        if not date_str:
            return None
        try:
            if ':' in date_str:
                dt = datetime.strptime(date_str, "%d-%b-%Y %H:%M:%S").replace(tzinfo=timezone.utc)
            else:
                dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)

            return dt
        except ValueError as err:
            logger.warning("Encountered error during datetime parsing of %s: %s", date_str, err)
            return None

class SECEdgarAdapter(BaseExchangeAdapter):
    """Connector for US SEC EDGAR recent company filings.

    SEC EDGAR explicitly requires a specific User-Agent format:'Sample Company Name AdminContact@<sample company domain>.com'
    """
    SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"

    def __init__(
        self, cik_list: list[str], user_agent: str, source_name: str = "SEC-EDGAR", timeout: float = 12.0
    ) -> None:
        super().__init__(source_name)
        self.cik_list = [cik.zfill(10) for cik in cik_list]
        self.user_agent = user_agent
        self.timeout = timeout

    async def fetch(self) -> list[RawCompanyFilingsItem]:
        headers = {"User-Agent": self.user_agent, "Accept-Encoding": "gzip, deflate"}
        items: list[RawCompanyFilingsItem] = []

        async with httpx.AsyncClient(headers=headers, timeout=self.timeout) as client:
            for cik in self.cik_list:
                url = self.SUBMISSIONS_URL.format(cik=cik)
                try:
                    res = await client.get(url)
                    if res.status_code != 200:
                        logger.warning("SEC EDGAR CIK %s returned status %s", cik, res.status_code)
                        continue
                    data = res.json()
                    company_name = data.get("name", "Unknown")
                    ticker = data.get("tickers", ["UNK"])[0] if data.get("tickers") else "UNK"
                    recent_filings = data.get("filings", {}).get("recent", {})
                    accession_numbers = recent_filings.get("accessionNumber", [])

                    filing_dates = recent_filings.get("filingDate", [])
                    forms = recent_filings.get("form", [])
                    primary_docs = recent_filings.get("primaryDocument", [])
                    descriptions = recent_filings.get("primaryDocDescription", [])

                    for i in range(min(10, len(accession_numbers))):
                        acc_num = accession_numbers[i]
                        acc_no_hyphen = acc_num.replace("-", "")
                        doc_name = primary_docs[i]
                        form_type = forms[i]
                        filing_date_str = filing_dates[i]
                        doc_desc = descriptions[i] or form_type

                        doc_url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc_no_hyphen}/{doc_name}"
                        title = f"[{ticker}] SEC Form {form_type}: {doc_desc}"
                        content = f"Company: {company_name} (CIK: {cik})\nForm: {form_type}\nDoc: {doc_desc}"
                    
                        items.append(
                            RawCompanyFilingsItem(
                                source=f"{self.source_name}:{ticker}",
                                source_filing_id=acc_num,
                                document_url=doc_url,
                                file_type=form_type,
                                title=title,
                                ticker=ticker,
                                company_name=company_name,
                                published_at=self._parse_date(filing_date_str),
                                content=content
                            )
                        )
                        # print(len(items))

                except Exception as exc:
                    logger.error("Failed fetching SEC EDGAR CIK %s: %s", cik, exc)

        # print(len(items))
        return items

class NSEIndiaAdapter(BaseExchangeAdapter):
    """ Connector for NSE company filiings
        Handles cookie session initialization required by NSE web endpoints.
    """
    HOME_URL = "https://www.nseindia.com"
    ANNOUNCEMENTS_URL = "https://www.nseindia.com/api/corporate-announcements?index=equities"

    def __init__(self, source_name: str = "NSE-India", timeout: float = 12.0) -> None:
        super().__init__(source_name)
        self.timeout = timeout

    async def fetch(self)->list[RawCompanyFilingsItem]:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "en-US,en;q=0.9",
        }

        items: list[RawCompanyFilingsItem] = []
        async with httpx.AsyncClient(headers=headers, timeout=self.timeout, follow_redirects=True) as client:
            try:
                await client.get(self.HOME_URL)
                res = await client.get(self.ANNOUNCEMENTS_URL)
                if res.status_code != 200:
                    logger.error("NSE Announcements API returned HTTP %s", res.status_code)
                    return []

                announcements = res.json()
                for entry in announcements:
                    ticker = entry.get("symbol", "NSE")
                    comp_name = entry.get("sm_name", "UNK")
                    file_id = entry.get("seq_id", "")
                    subject = entry.get("desc", "").strip()
                    details = entry.get("attchmntText", "").strip()
                    att_url = entry.get("attchmntFile", "")
                    broadcast_time_str = entry.get("an_dt")

                    if not details and not subject:
                        continue

                    title = f"[{ticker}] {subject or details[:80]}"
                    content = f"Company Symbol: {ticker}\nCompany Name: {comp_name}\nSubject: {subject}\nDetails: {details}"

                    # Unique identifier key derived from symbol & broadcast timestamp
                    # unique_id = f"{symbol}_{broadcast_time_str}"

                    items.append(
                        RawCompanyFilingsItem(
                            source=f"{self.source_name}:{ticker}",
                            source_filing_id=file_id,
                            document_url=att_url if att_url else "",
                            file_type="",
                            title=title,
                            ticker=ticker,
                            company_name=comp_name,
                            published_at=self._parse_date(broadcast_time_str),
                            content=content
                        )
                    )

            except Exception as exc:
                logger.error("Error Executing NSE Adapter: %s", exc)

        return items

# I will later include BSEAdapter by using chromium browser to avoid the Akamai block


# class BSEIndiaAdapter(BaseExchangeAdapter):
#     "Connector for BSE India"
#     ANNOUNCEMENTS_URL = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryData/w"

#     def __init__(self, source_name: str = "BSE-India", timeout: float = 15.0)->None:
#         super().__init__(source_name=source_name)
#         self.timeout = timeout

#     async def fetch(self)->list[RawNewsItem]:
#         headers = {
#             "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
#             "Accept": "application/json, text/plain, */*",
#             "Accept-Language": "en-US,en;q=0.9",
#             "Origin": "https://www.bseindia.com",
#             "Referer": "https://www.bseindia.com/",
#             "Connection": "keep-alive",
#         }
#         params = {
#             "pageno": "1",
#             "strCat": "-1",
#             "strPrevDate": "20261021",
#             "strToDate": "20261022", 
#             "strScrip": "",
#             "strSearch": "P",
#             "strType": "C"
#         }

#         items: list[RawNewsItem] = []

#         async with async_curl.AsyncSession(impersonate="chrome120") as client:
#             try:
#                 res = await client.get(self.ANNOUNCEMENTS_URL, params=params)
#                 if(res.status_code != 200):
#                     logger.error("BSE API error returned status %s", res.status_code)
#                     return []

#                 data = res.json()
#                 announcements = data.get("Table", [])

#                 for item in announcements:
#                     scrip_cd = item.get("SCRIP_CD", "BSE")
#                     symbol = item.get("SLONGNAME", scrip_cd)
#                     headline = item.get("NEWSSUB", "").strip()
#                     details = item.get("NEWS_DT", "").strip()
#                     attachment_file = item.get("ATTACHMENTNAME", "")
#                     dissem_time = item.get("DisseminationDT")

#                     attachment_url = (
#                         f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{attachment_file}"
#                         if attachment_file
#                         else "https://www.bseindia.com/corporates/ann.html"
#                     )

#                     title = f"[{symbol}] {headline}"
#                     content = f"Security: {symbol} ({scrip_cd})\nSubject: {headline}\nDetails: {details}"

#                     published_dt = None
#                     if dissem_time:
#                         try:
#                             # Format usually ISO or "2026-10-21T18:30:00"
#                             published_dt = datetime.fromisoformat(dissem_time).replace(
#                                 tzinfo=timezone.utc
#                             )
#                         except ValueError:
#                             pass

#                     items.append(
#                         RawNewsItem(
#                             source=f"{self.source_name}:{scrip_cd}",
#                             url=attachment_url,
#                             title=title,
#                             published_at=published_dt,
#                             content=content,
#                         )
#                     )

#             except Exception as exc:
#                 logger.error("Error executing BSE India connector: %s", exc)

#         return items
                                 



class ExchangeAnnouncementsEngine(BaseNewsConnector):
    """Unified Orchestrator fetching concurrently across configured exchange adapters."""

    def __init__(
        self,
        adapters: list[BaseExchangeAdapter],
        source_name: str = "ExchangeAnnouncements",
    ) -> None:
        super().__init__(source_name=source_name)
        self.adapters = adapters

    async def fetch(self) -> list[RawCompanyFilingsItem]:
        """Concurrently invoke all exchange sub-adapters."""
        tasks = [adapter.fetch() for adapter in self.adapters]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_items: list[RawCompanyFilingsItem] = []
        for result in results:
            if isinstance(result, Exception):
                logger.error("Adapter failed execution during gather: %s", result)
            elif isinstance(result, list):
                all_items.extend(result)

        return all_items


if __name__ == "__main__":
    async def main() -> None:

        # Instantiate adapters with regulatory compliant User-Agents
        sec_adapter = SECEdgarAdapter(
            cik_list=["0000006201", "0000320193"],
            user_agent="ArthaGraph dev@example.com",
        )
        nse_adapter = NSEIndiaAdapter()
        # bse_adapter = BSEIndiaAdapter()

        engine = ExchangeAnnouncementsEngine(
            adapters=[nse_adapter]
        )

        logger.info("Starting Exchange Announcements fetch batch...")
        items = await engine.fetch()
        logger.info("Successfully fetched %d disclosure items.", len(items))

        for item in items[:5]:
            print("---")
            print(item)

    asyncio.run(main())