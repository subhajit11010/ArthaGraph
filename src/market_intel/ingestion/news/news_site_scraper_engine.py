import time
from datetime import datetime
import requests
from bs4 import BeautifulSoup
import time
import json
import logging
import re
import asyncio
import trafilatura
import httpx
from typing import Any
from urllib.parse import urljoin, urlparse
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

from src.market_intel.ingestion.news.services.new_article_data_extraction import extract_article_data
from src.market_intel.ingestion.news.workers.chrome_cdp_worker import ChromiumCDPWorker
from src.market_intel.ingestion.news.services.news_object_creation import create_news_object
from src.market_intel.ingestion.news.services.endpoint_checkpoint_store import EndpointCheckpointStore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ANTIBOT_WEBSITE_ENDPOINTS = {}


class FinancialNewsScraperForNormalSites:       # here Normal Sites means those sites which allow httpx connections and don't impose anti-bot firewalls
    def __init__(self):
        # self.headers = {
        #     "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        #                   "AppleWebKit/537.36 (KHTML, like Gecko) "
        #                   "Chrome/128.0.0.0 Safari/537.36",
        #     "Accept-Language": "en-US,en;q=0.9"
        # }

        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "Sec-Ch-Ua": '"Chromium";v="131", "Not_A Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
        self.client = httpx.AsyncClient(
            headers=self.headers, http2=True, follow_redirects=True, timeout=10.0
        )

    async def close(self):
        await self.client.aclose()

    # async def _extract_full_content(self, article_url: str) -> str:
    #     """
    #     Uses trafilatura to automatically extract clean full article text,
    #     bypassing boilerplate ads, sidebars, and footers.
    #     """
    #     print("Entered content extraction phase....")
    #     try:
    #         # downloaded = await asyncio.to_thread(trafilatura.fetch_url, article_url)
    #         # if downloaded:
    #         #     # Extract main text
    #         #     content = await asyncio.to_thread(trafilatura.extract, downloaded, include_comments=False, include_tables=True)
    #         #     if content:
    #         #         return content
    #         response = await self.client.get(article_url)
    #         response.raise_for_status()

    #         content = await asyncio.to_thread(
    #             trafilatura.extract,
    #             response.text,
    #             include_comments=False,
    #             include_tables=True,
    #         )
    #         return content or ""
    #     except Exception as e:
    #         print(f"Trafilatura extraction failed for {article_url}: {e}")

    #     return ""

    async def scrape_businessupturn(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        checkpoint: EndpointCheckpointStore | None = None
    ) -> list[Any]:
        """
        Scrapes news from Business Upturn categories, collecting titles, timestamps,
        and full article bodies via Trafilatura.
        """
        BASE_URL = "https://businessupturn.com"
        SITE_NAME = "businessupturn"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints = [
                "https://businessupturn.com/category/business",
                "https://businessupturn.com/category/finance/stock-market",
            ]

        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("starting scraping business upturn..")
        # for endpoint in endpoints[start_idx:]:
        for idx in range(start_idx, len(endpoints)):
            endpoint = endpoints[idx]
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                article_links = soup.select(
                    'a[class*="article-card-module"][class*="__link"]'
                )
                # print(article_links)

                valid_urls = []
                for a_tag in article_links:
                    # print(a_tag)
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    print(raw_href)

                    url = urljoin(BASE_URL, raw_href).split("#")[0].rstrip("/")
                    if url in seen_urls:
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    # for url, full_content in zip(batch, contents):
                    # if full_content:
                    #     results.append({"url": url, "content": full_content})

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "business upturn",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    # Add delay after each batch of 2, except after the final batch
                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    async def scrape_kalkine(
        self,
        endpoints: list[str] | None = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        checkpoint: EndpointCheckpointStore | None = None
    ) -> list[Any]:
        BASE_URL = "https://www.kalkine.co.in/"
        API_URL = "https://www.kalkine.co.in/article-page-list"

        SITE_NAME = "kalkine"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints = [
                "https://www.kalkine.co.in/article/mining",
                "https://www.kalkine.co.in/article/healthcare",
                "https://www.kalkine.co.in/article/financial",
                "https://www.kalkine.co.in/article/real-estate",
                "https://www.kalkine.co.in/article/energy",
                "https://www.kalkine.co.in/article/consumer",
                "https://www.kalkine.co.in/article/industrials",
                "https://www.kalkine.co.in/article/utilities",
                "https://www.kalkine.co.in/article/retail",
                "https://www.kalkine.co.in/article/technology",
                "https://www.kalkine.co.in/article/travel",
                "https://www.kalkine.co.in/article/small-cap-stocks",
                "https://www.kalkine.co.in/article/growth",
                "https://www.kalkine.co.in/article/blue-chip-stocks",
                "https://www.kalkine.co.in/article/investment",
                "https://www.kalkine.co.in/article/technical",
                "https://www.kalkine.co.in/article/nifty-50",
                "https://www.kalkine.co.in/article/dividend",
                "https://www.kalkine.co.in/article/penny",
                "https://www.kalkine.co.in/article/us-stocks",
                "https://www.kalkine.co.in/article/news",
                "https://www.kalkine.co.in/article/daily-wrap",
                "https://www.kalkine.co.in/article/economic",
                "https://www.kalkine.co.in/article/earnings",
                "https://www.kalkine.co.in/article/general",
                "https://www.kalkine.co.in/article/premium",
                "https://www.kalkine.co.in/article/business-finance",
                "https://www.kalkine.co.in/article/blockchain-crypto",
                "https://www.kalkine.co.in/article/announcements",
                "https://www.kalkine.co.in/article/ma",
                "https://www.kalkine.co.in/article/buy-backs",
            ]

        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("staring scraping kalkine..")
        # for endpoint in endpoints:
        for idx in range(start_idx, len(endpoints)):
            endpoint = endpoints[idx]
            try:
                # response = await self.client.get(endpoint)
                # response.raise_for_status()
                # soup = BeautifulSoup(response.text, 'html.parser')
                # cards = soup.select("div.inner-blog-item")
                # candidate_tags = (
                #     [
                #         a
                #         for card in cards
                #         for a in card.select('a.articlelistimg[href], a[href*="/article/"]')
                #     ]
                #     if cards
                #     else soup.find_all("a", href=True)
                # )
                category_slug = endpoint.rstrip("/").split("/")[-1]
                params = {
                    "draw": "1",
                    "columns[0][data]": "",
                    "columns[0][name]": "",
                    "columns[0][searchable]": "true",
                    "columns[0][orderable]": "true",
                    "columns[0][search][value]": "",
                    "columns[0][search][regex]": "false",
                    "order[0][column]": "0",
                    "order[0][dir]": "desc",
                    "order[0][name]": "",
                    "start": "0",
                    "length": str(min(limit_per_endpoint, 8)),
                    "search[value]": "",
                    "search[regex]": "false",
                    "category": category_slug,
                    "_": str(int(time.time() * 1000)),
                }
                headers = {
                    "Accept": "application/json, text/javascript, */*; q=0.01",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": endpoint,
                    "X-Requested-With": "XMLHttpRequest",
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                        " (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
                    ),
                }

                # await self.client.get(endpoint, headers={"User-Agent": headers["User-Agent"]})
                response = await self.client.get(
                    API_URL, params=params, headers=headers
                )
                response.raise_for_status()
                payload = response.json()

                raw_data = payload.get("data", [])
                items = []
                for row in raw_data:
                    for key in row.keys():
                        if row.get(key):  # Check in case the last row only has 1 item
                            items.append(row[key])

                # print("Raw Data: ", raw_data)
                # items = raw_data.values() if isinstance(raw_data, dict) else raw_data
                # print(items)
                print("Length: ", len(items))

                valid_urls = []
                for item in items:
                    if len(valid_urls) >= limit_per_endpoint:
                        break
                    # print("a_tag:", a_tag)
                    record = (
                        next(iter(item.values()))
                        if isinstance(item, dict) and "urls" not in item
                        else item
                    )
                    if not isinstance(record, dict):
                        continue

                    raw_href = (record.get("urls") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].rstrip("/")
                    # print("URL: ", url)
                    # parsed = urlparse(url)

                    # # Validation filters: valid HTTP(S) Kalkine article URL, not self/category, not duplicate
                    # path_parts = [p for p in parsed.path.split("/") if p]
                    # if (
                    #     parsed.scheme not in ("http", "https")
                    #     or not parsed.netloc.endswith("kalkine.co.in")
                    #     or len(path_parts) != 2
                    #     or path_parts[0] != "article"
                    #     or url == endpoint.rstrip("/")
                    #     or url in seen_urls
                    # ): continue
                    if url in seen_urls:
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "kalkine",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    # Add delay after each batch of 2, except after the final batch
                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    async def scrape_indiatimes(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:
        """
        Scrapes news from India times
        """
        BASE_URL = "https://timesofindia.indiatimes.com"

        article_pattern = re.compile(r"/articleshow/\d+\.cms$")
        if endpoints is None:
            endpoints = [
                "https://timesofindia.indiatimes.com/business/international-business",
                "https://timesofindia.indiatimes.com/business/infrastructure",
                "https://timesofindia.indiatimes.com/business/markets",
                "https://timesofindia.indiatimes.com/business/india-business",
            ]

        results = []
        seen_urls = set()

        print("starting scraping india times..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'figure a[href*="/articleshow/"], a[href*="/articleshow/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("indiatimes.com")
                        or not article_pattern.search(parsed.path)
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "india times",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_powerpeakdigest(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://powerpeakdigest.com"
        if endpoints is None:
            endpoints = [
                "https://powerpeakdigest.com/news-india",
                "https://powerpeakdigest.com/renewable-energy-3",
                "https://powerpeakdigest.com/generation-3",
                "https://powerpeakdigest.com/td",
                "https://powerpeakdigest.com/electric-mobility",
                "http://powerpeakdigest.com/policyandprogrammes",
                "https://powerpeakdigest.com/finance",
                "https://powerpeakdigest.com/leadership",
                "https://powerpeakdigest.com/news-global",
            ]

        results = []
        seen_urls = set()

        print("starting scraping power peak digest..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select("h3.entry-title a.tpg-post-link")

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("powerpeakdigest.com")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "power peak digest",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_larsentourbo(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.larsentoubro.com"
        API_URL = "https://www.larsentoubro.com/api/news-listing"
        if endpoints is None:
            endpoints = ["https://www.larsentoubro.com/news-stories"]

        results = []
        seen_urls = set()

        print("starting scraping larsen tourbo..")
        for endpoint in endpoints:
            try:

                params = {
                    "type": "all",  # Options: "all", "news", "press-releases", "stories"
                    "pagecount": max(
                        limit_per_endpoint, 9
                    ),  # Number of items to return (can increase to match limit_per_endpoint)
                    "firstPath": "news-stories",
                }

                headers = {
                    "accept": "*/*",
                    "accept-language": "en-US,en;q=0.9",
                    "referer": "https://www.larsentoubro.com/news-stories",
                    "sec-ch-ua": '"Not-A.Brand";v="99", "Google Chrome";v="157", "Chromium";v="157"',
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": '"Windows"',
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
                }

                response = await self.client.get(
                    API_URL, params=params, headers=headers
                )
                response.raise_for_status()
                items = response.json().get("data", [])

                valid_urls = []
                for item in items:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    url = (item.get("url") or "").strip().split("#")[0].split("?")[0]
                    if not url or url in seen_urls:
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "larsen tourbo",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_sahi(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.sahi.com"
        if endpoints is None:
            endpoints = [
                "https://www.sahi.com/news/category/breaking-news",
                "https://www.sahi.com/news/category/market-updates",
            ]

        results = []
        seen_urls = set()

        print("starting scraping sahi..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'div.grid a.cursor-pointer[href^="/news/"], div.grid a.cursor-pointer[href^="/blogs/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.path.startswith(("/news/", "/blogs/"))
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "sahi",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_tradingview(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.tradingview.com/"
        if endpoints is None:
            endpoints = [
                "https://in.tradingview.com/news",
            ]

        results = []
        seen_urls = set()

        print("starting scraping trading view..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'div[data-qa-id="news_top_stories-content"] a[href^="/news/"], '
                    'a:has(article[data-qa-id="news-headline-card"])'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("tradingview.com")
                        or not parsed.path.startswith("/news/")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "trading view",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_cnbctv(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.cnbctv18.com"
        if endpoints is None:
            endpoints = [
                "https://www.cnbctv18.com/business",
                "https://www.cnbctv18.com/economy",
                "https://www.cnbctv18.com/market",
            ]

        results = []
        seen_urls = set()

        print("starting scraping cnbctv..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    "article.mnf a.mnlnkk[href], article.story-item div.story-meta > a[href]"
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("cnbctv18.com")
                        or not parsed.path.endswith(".htm")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "cnbctv",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_simplywallstreet(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://simplywall.st"
        if endpoints is None:
            endpoints = [
                "https://simplywall.st/news/gb",
                "https://simplywall.st/news/in",
                "https://simplywall.st/news/us",
            ]

        results = []
        seen_urls = set()

        print("starting scraping simplywallstreet..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'div[data-cy-id="list-article"] article a[href*="/news/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("simplywall.st")
                        or "/news/" not in parsed.path
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "simplywallstreet",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_whalesbook(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        checkpoint: EndpointCheckpointStore | None = None
    ) -> list[Any]:

        API_URL = "https://app2.whalesbook1.shop/published-news-collection/v3/free"

        SITE_NAME = "kalkine"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        sectors = [
            "Economy",
            "Banking/Finance",
            "Technology",
            "Auto",
            "Energy",
            "Healthcare/Biotech",
            "Consumer Products",
            "Industrial Goods/Services",
            "Media and Entertainment",
            "Transportation",
            "Telecom",
            "Real Estate",
            "Startups/VC",
            "Mutual Funds",
            "Personal Finance",
            "Commodities",
            "International News",
            "IPO",
            "Other",
        ]

        models = ["MarketNews", "CorporateNews"]

        category_slugs: list[str] = []
        for model in models:
            for sector in sectors:
                category_slugs.append(f"{model}_{sector}")

        if start_idx >= len(category_slugs):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("starting scraping whalesbook..")
        for idx in range(start_idx, len(category_slugs)):
            slug = category_slugs[idx]
            model, _, sector = slug.partition("_")

            # for model in models:
            #     for sector in sectors:
            try:
                headers = {
                    "accept": "application/json, text/plain, */*",
                    "accept-language": "en-US,en;q=0.9",
                    "content-type": "application/json",
                    "ngrok-skip-browser-warning": "true",
                    "origin": "https://www.whalesbook.com",
                    "referer": "https://www.whalesbook.com/",
                    "sec-ch-ua": '"Not-A.Brand";v="99", "Google Chrome";v="157", "Chromium";v="157"',
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": '"Windows"',
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "cross-site",
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
                }

                if model == "MarketNews":
                    payload = {
                        "endDate": "2026-11-22T14:29:00.027Z",
                        "language": "English",
                        "limit": min(limit_per_endpoint, 12),
                        "page": 1,
                        "sector": sector,
                        "startDate": "2026-11-19T14:29:00.027Z",
                    }
                elif model == "CorporateNews":
                    payload = {
                        "endDate": "2026-11-22T15:12:02.088Z",
                        "language": "English",
                        "limit": min(limit_per_endpoint, 12),
                        "model": "CorporateNews",
                        "page": 1,
                        "sector": sector,
                        "startDate": "2026-11-19T15:12:02.088Z",
                    }

                response = await self.client.post(
                    API_URL, headers=headers, json=payload
                )
                response.raise_for_status()
                items = response.json().get("data", [])

                valid_urls = []
                for item in items:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    url = (
                        (item.get("newsUrl") or "").strip().split("#")[0].split("?")[0]
                    )
                    if not url or url in seen_urls:
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if (
                            not record
                            or not record.get("title")
                            or not record.get("content")
                        ):
                            logger.warning(
                                "Skipping article due to missing title/content: %s", url
                            )
                            continue

                        results.append(
                            create_news_object(
                                {
                                    "source": "whalesbook",
                                    "url": url,
                                    "title": record["title"],
                                    "author": record["author"],
                                    "date": record["date"],
                                    "content": record["content"],
                                }
                            )
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except httpx.HTTPError as e:
                print(
                    f"Error accessing endpoint with sector: {sector} and model: {model}: {e}"
                )

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    async def scrape_equitybulls(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 1.0,
        checkpoint: EndpointCheckpointStore | None = None
    ) -> list[Any]:

        BASE_URL = "https://www.equitybulls.com"
        SITE_NAME = "equitybulls"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints = [
                "https://www.equitybulls.com/industries",
                "https://www.equitybulls.com/category/4/stock-report",
                "https://www.equitybulls.com/category/3/ipo-news",
                "https://www.equitybulls.com/category/2/market-commentary",
                "https://www.equitybulls.com/category/1/research",
                "https://www.equitybulls.com/category/12/commodities",
                "https://www.equitybulls.com/category/16/sme-stocks",
                "https://www.equitybulls.com/category/7/mutual-funds",
                "https://www.equitybulls.com/keyword/resultupdate",
                "https://www.equitybulls.com/keyword/orderwin",
                "https://www.equitybulls.com/keyword/fy2025",
                "https://www.equitybulls.com/keyword/fy2026",
                "https://www.equitybulls.com/keyword/fy26",
                "https://www.equitybulls.com/keyword/h1fy27",
                "https://www.equitybulls.com/keyword/q2fy27",
                "https://www.equitybulls.com/keyword/h1fy2027",
                "https://www.equitybulls.com/keyword/q4fy26",
                "https://www.equitybulls.com/keyword/q2fy2027",
                "https://www.equitybulls.com/keyword/q4fy2026",
                "https://www.equitybulls.com/keyword/q4fy25",
                "https://www.equitybulls.com/keyword/q4fy2025",
                "https://www.equitybulls.com/keyword/q2fy26",
                "https://www.equitybulls.com/keyword/h1fy26",
                "https://www.equitybulls.com/keyword/q1fy27",
                "https://www.equitybulls.com/keyword/pharmaceuticals",
                "https://www.equitybulls.com/keyword/q2fy2026",
                "https://www.equitybulls.com/keyword/h1fy2026",
                "https://www.equitybulls.com/keyword/q1fy25",
                "https://www.equitybulls.com/keyword/q1fy2025",
                "https://www.equitybulls.com/keyword/q1fy2027",
                "https://www.equitybulls.com/keyword/finaldividend",
                "https://www.equitybulls.com/keyword/acquisition",
                "https://www.equitybulls.com/keyword/mou",
                "https://www.equitybulls.com/keyword/loa",
                "https://www.equitybulls.com/keyword/fundraising",
                "https://www.equitybulls.com/keyword/q2fy25",
                "https://www.equitybulls.com/keyword/h1fy25",
                "https://www.equitybulls.com/keyword/q2fy2025",
                "https://www.equitybulls.com/keyword/h1fy2025",
                "https://www.equitybulls.com/keyword/partnership",
                "https://www.equitybulls.com/keyword/q1fy26",
                "https://www.equitybulls.com/keyword/q1fy2026",
                "https://www.equitybulls.com/keyword/usfda",
                "https://www.equitybulls.com/keyword/appointment",
                "https://www.equitybulls.com/keyword/realty",
                "https://www.equitybulls.com/keyword/expansion",
                "https://www.equitybulls.com/keyword/nbfc",
                "https://www.equitybulls.com/keyword/businessupdate",
                "https://www.equitybulls.com/keyword/industrialproducts",
                "https://www.equitybulls.com/keyword/dividend",
                "https://www.equitybulls.com/keyword/q3fy26",
                "https://www.equitybulls.com/keyword/salesvolume",
                "https://www.equitybulls.com/keyword/civilconstruction",
                "https://www.equitybulls.com/keyword/itenabledservices",
                "https://www.equitybulls.com/keyword/q3fy25",
                "https://www.equitybulls.com/keyword/9mfy26",
                "https://www.equitybulls.com/keyword/9mfy2025",
                "https://www.equitybulls.com/keyword/9mfy25",
                "https://www.equitybulls.com/keyword/q3fy2025",
                "https://www.equitybulls.com/keyword/q3fy2026",
                "https://www.equitybulls.com/keyword/orderswin",
                "https://www.equitybulls.com/keyword/9mfy2026",
                "https://www.equitybulls.com/keyword/approval",
                "https://www.equitybulls.com/keyword/loi",
                "https://www.equitybulls.com/keyword/investment",
                "https://www.equitybulls.com/keyword/agreement",
                "https://www.equitybulls.com/keyword/newstore",
                "https://www.equitybulls.com/keyword/telecomservices",
                "https://www.equitybulls.com/keyword/specialtychemicals",
                "https://www.equitybulls.com/keyword/interimdividend",
                "https://www.equitybulls.com/keyword/hcltechnologies",
                "https://www.equitybulls.com/keyword/ine860a01027",
                "https://www.equitybulls.com/keyword/commercialvehicles",
                "https://www.equitybulls.com/keyword/electricalequipment",
                "https://www.equitybulls.com/keyword/rightsissue",
                "https://www.equitybulls.com/keyword/recognition",
                "https://www.equitybulls.com/keyword/railtelcorporationofindia",
                "https://www.equitybulls.com/keyword/residential",
                "https://www.equitybulls.com/keyword/heavyelectricalequipment",
                "https://www.equitybulls.com/keyword/collaboration",
                "https://www.equitybulls.com/keyword/recorddate",
                "https://www.equitybulls.com/keyword/jv",
                "https://www.equitybulls.com/keyword/bonusissue",
                "https://www.equitybulls.com/keyword/ine0dd101019",
                "https://www.equitybulls.com/keyword/commercial",
                "https://www.equitybulls.com/keyword/tataconsultancyservices",
                "https://www.equitybulls.com/keyword/award",
                "https://www.equitybulls.com/keyword/strategicpartnership",
                "https://www.equitybulls.com/keyword/tcs",
                "https://www.equitybulls.com/keyword/ine467b01029",
                "https://www.equitybulls.com/keyword/defence",
                "https://www.equitybulls.com/keyword/sharesallotment",
                "https://www.equitybulls.com/keyword/specialityretail",
                "https://www.equitybulls.com/keyword/commercialproduction",
                "https://www.equitybulls.com/keyword/l1",
                "https://www.equitybulls.com/keyword/nifty",
                "https://www.equitybulls.com/keyword/2wheelers",
                "https://www.equitybulls.com/keyword/lemontreehotels",
                "https://www.equitybulls.com/keyword/india",
                "https://www.equitybulls.com/keyword/ine970x01018",
                "https://www.equitybulls.com/keyword/industrialmachinery",
                "https://www.equitybulls.com/keyword/preferentialissue",
                "https://www.equitybulls.com/keyword/ncds",
                "https://www.equitybulls.com/keyword/lupin",
                "https://www.equitybulls.com/keyword/bengaluru",
                "https://www.equitybulls.com/keyword/subsidiary",
                "https://www.equitybulls.com/keyword/infosys",
                "https://www.equitybulls.com/keyword/inspection",
                "https://www.equitybulls.com/keyword/ine326a01037",
                "https://www.equitybulls.com/keyword/infy",
                "https://www.equitybulls.com/keyword/utilityvehicles",
                "https://www.equitybulls.com/keyword/manufacturingfacility",
                "https://www.equitybulls.com/keyword/milestone",
                "https://www.equitybulls.com/keyword/ine010b01027",
                "https://www.equitybulls.com/keyword/zyduslifesciences",
                "https://www.equitybulls.com/keyword/ine009a01021",
                "https://www.equitybulls.com/keyword/thomascookindia",
                "https://www.equitybulls.com/keyword/realestate",
                "https://www.equitybulls.com/keyword/gujarat",
                "https://www.equitybulls.com/keyword/ine332a01027",
                "https://www.equitybulls.com/keyword/larsenandtoubro",
                "https://www.equitybulls.com/keyword/stocksplit",
                "https://www.equitybulls.com/keyword/airlines",
                "https://www.equitybulls.com/keyword/gems",
                "https://www.equitybulls.com/keyword/jewellery",
                "https://www.equitybulls.com/keyword/rategaintraveltechnologies",
                "https://www.equitybulls.com/keyword/baazarstyleretail",
                "https://www.equitybulls.com/keyword/ceo",
                "https://www.equitybulls.com/keyword/ine0cli01024",
                "https://www.equitybulls.com/keyword/namechange",
                "https://www.equitybulls.com/keyword/nse",
                "https://www.equitybulls.com/keyword/chennai",
                "https://www.equitybulls.com/keyword/contract",
                "https://www.equitybulls.com/keyword/mumbai",
                "https://www.equitybulls.com/keyword/inauguration",
                "https://www.equitybulls.com/keyword/electricutilities",
                "https://www.equitybulls.com/keyword/retail",
                "https://www.equitybulls.com/keyword/stakeacquisition",
                "https://www.equitybulls.com/keyword/commercialservices",
                "https://www.equitybulls.com/keyword/ine018a01030",
                "https://www.equitybulls.com/keyword/stylebaazar",
                "https://www.equitybulls.com/keyword/defense",
                "https://www.equitybulls.com/keyword/ipo",
                "https://www.equitybulls.com/keyword/mahindraandmahindra",
                "https://www.equitybulls.com/keyword/nhai",
                "https://www.equitybulls.com/keyword/hyderabad",
                "https://www.equitybulls.com/keyword/subdivision",
                "https://www.equitybulls.com/keyword/hdfcsecurities",
                "https://www.equitybulls.com/keyword/mining",
                "https://www.equitybulls.com/keyword/finalapproval",
                "https://www.equitybulls.com/keyword/ntpc",
                "https://www.equitybulls.com/keyword/railvikasnigam",
                "https://www.equitybulls.com/keyword/travelsupportservices",
                "https://www.equitybulls.com/keyword/ites",
                "https://www.equitybulls.com/keyword/software",
                "https://www.equitybulls.com/keyword/ine101a01026",
                "https://www.equitybulls.com/keyword/operationalupdate",
                "https://www.equitybulls.com/keyword/bhartiairtel",
            ]

        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("starting scraping equitybulls..")
        # for endpoint in endpoints:
        for idx in range(start_idx, len(endpoints)):
            endpoint = endpoints[idx]
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'main#main a.lead-link[href^="/news/"], main#main a.row-title[href^="/news/"], div.card-grid.list-more article.card a.card-media[href^="/news/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.path.startswith("/news/")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "equitybulls",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    async def scrape_univest(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://univest.in"
        if endpoints is None:
            endpoints = [
                "https://univest.in/blogs/category/https-univest-in-blogs-category-results",
                "https://univest.in/blogs/category/penny-stocks",
                "https://univest.in/blogs/category/news",
                "https://univest.in/blogs/category/market",
                "https://univest.in/blogs/category/ipo",
                "https://univest.in/blogs/category/best-stocks",
            ]

        results = []
        seen_urls = set()

        print("starting scraping simplywallstreet..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select('div.grid > a[href^="/blogs/"]')

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.path.startswith("/blogs/")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "univest",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_moneycontrol(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.moneycontrol.com"
        if endpoints is None:
            endpoints = [
                "https://moneycontrol.com/news/business/economy",
                "https://moneycontrol.com/news/business/companies",
                "https://www.moneycontrol.com/news/business/mutual-funds",
                "https://www.moneycontrol.com/news/business/personal-finance",
                "https://moneycontrol.com/news/business/ipo",
                "https://www.moneycontrol.com/news/business/startup",
                "https://www.moneycontrol.com/news/business/deals-and-mergers",
                "https://www.moneycontrol.com/news/business/banking",
                "https://www.moneycontrol.com/news/business/markets",
                "https://www.moneycontrol.com/news/business/stocks",
                "https://www.moneycontrol.com/news/business/commodities",
                "https://www.moneycontrol.com/news/business/earnings",
            ]

        results = []
        seen_urls = set()

        print("starting scraping moneycontrol..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'ul#cagetory li[id^="newslist-"] > a[href]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("moneycontrol.com")
                        or not parsed.path.endswith(".html")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "moneycontrol",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_marketsmojo(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.marketsmojo.com"
        if endpoints is None:
            endpoints = ["https://www.marketsmojo.com/news/markets-today"]

        results = []
        seen_urls = set()

        print("starting scraping marketsmojo..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    "div.news-article-card a:has(h2.card-title), "
                    "div.news-article-card a:has(div.card-title)"
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("marketsmojo.com")
                        or "/news/" not in parsed.path
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "marketsmojo",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_zeebiz(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.zeebiz.com"
        if endpoints is None:
            endpoints = [
                "https://www.zeebiz.com/markets/stocks",
                "https://www.zeebiz.com/markets/ipo",
                "https://www.zeebiz.com/markets/commodities",
                "https://www.zeebiz.com/topics/infra",
                "https://www.zeebiz.com/real-estate",
                "https://www.zeebiz.com/automobile",
                "https://www.zeebiz.com/companies",
            ]

        results = []
        seen_urls = set()

        print("starting scraping zeebiz..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'div[class*="ui-componets_card"] a[href^="/markets/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.path.startswith("/markets/")
                        or not parsed.path.split("-")[-1].isdigit()
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "zeebiz",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_niftytrader(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://www.niftytrader.in"
        if endpoints is None:
            endpoints = [
                "https://www.niftytrader.in/markets/finance-and-economy-news",
                "https://www.niftytrader.in/markets/ipo-news",
                "https://www.niftytrader.in/markets/stock-market-news",
                "https://www.niftytrader.in/markets/business-news",
            ]

        results = []
        seen_urls = set()

        print("starting scraping niftytrader..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    "div.block-inner div.p-wrap[data-pid] a.p-flink[href]"
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("niftytrader.in")
                        or parsed.path in ("", "/")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "niftytrader",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_hdfcsky(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://hdfcsky.com"
        if endpoints is None:
            endpoints = [
                "https://hdfcsky.com/news/live/business-news",
                # "https://hdfcsky.com/news/live/international-news",
                # "https://hdfcsky.com/news/live/ipo-news",
                # "https://hdfcsky.com/news/live/markets-news",
                # "https://hdfcsky.com/news/live/union-budget"
            ]

        results = []
        seen_urls = set()

        print("starting scraping hdfcsky..")
        for endpoint in endpoints:
            try:
                response = await self.client.get(endpoint)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, "html.parser")
                candidate_tags = soup.select(
                    'div:has(> div[data-name="mainColumn"]) a[href^="/news/"]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    # Clean fragments (#WEB-AL-business) and query strings
                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    # Validation filters for valid news links
                    path_parts = [p for p in parsed.path.split("/") if p]
                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("hdfcsky.com")
                        or not parsed.path.startswith("/news/")
                        or parsed.path.startswith("/news/live/")
                        or len(path_parts) < 2
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    tasks = [extract_article_data(url) for url in batch]
                    contents = await asyncio.gather(*tasks)

                    for url, record in zip(batch, contents):
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "hdfcsky",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if len(batch) == batch_size:
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except httpx.HTTPError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_upstox(
        self,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
    ) -> list[Any]:

        BASE_URL = "https://upstox.com"
        API_URL = "https://service.upstox.com/content/open/v5/news/sub-category/news/list/market-news/stocks"

        params = {
            "page": 1,  # Increment this (1, 2, 3...) to paginate through all 536 pages
            "pageSize": 24,  # Number of articles per request
        }

        headers = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "en-US,en;q=0.9",
            "origin": "https://upstox.com",
            "referer": "https://upstox.com/",
            "sec-ch-ua": '"Not-A.Brand";v="99", "Google Chrome";v="157", "Chromium";v="157"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
            "accept-encoding": "gzip, deflate",
        }

        results = []
        seen_urls = set()
        valid_urls = []
        page = 1

        print("starting scraping upstox..")

        try:
            while len(valid_urls) < limit_per_endpoint:
                params = {
                    "page": page,
                    "pageSize": 24,
                }
                response = await self.client.get(
                    API_URL, headers=headers, params=params
                )
                response.raise_for_status()

                payload = response.json()
                items = payload.get("data", [])
                if not items:
                    break

                for item in items:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    url = (
                        (item.get("contentUrl") or "")
                        .strip()
                        .split("#")[0]
                        .split("?")[0]
                    )
                    if not url or url in seen_urls:
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                total_pages = (
                    payload.get("metaData", {}).get("page", {}).get("totalPages", 1)
                )
                if page >= total_pages:
                    break

                page += 1

            for i in range(0, len(valid_urls), batch_size):
                batch = valid_urls[i : i + batch_size]

                tasks = [extract_article_data(url) for url in batch]
                contents = await asyncio.gather(*tasks)

                for url, record in zip(batch, contents):
                    if not record or not record.get("title") or not record.get("content"):
                        logger.warning("Skipping article due to missing title/content: %s", url)
                        continue

                    results.append(
                        create_news_object({
                            "source": "upstox",
                            "url": url,
                            "title": record["title"],
                            "author": record["author"],
                            "date": record["date"],
                            "content": record["content"],
                        })
                    )

                if len(batch) == batch_size:
                    print(
                        f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                    )
                    await asyncio.sleep(delay)

        except httpx.HTTPError as e:
            print(f"Error accessing Upstox API: {e}")

        return results

    async def scrape_seekingalpha(
        self,
        # worker: ChromiumCDPWorker,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        checkpoint: EndpointCheckpointStore | None = None,
        # cdp_url: str = "http://localhost:9222",
    ) -> list[Any]:

        BASE_URL = "https://seekingalpha.com"
        API_URL = "https://seekingalpha.com/api/v3/news"
        SITE_NAME = "seekingalpha"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints_to_category = {
                "https://seekingalpha.com/market-news/earnings-calls-insights": "transcript-insights",
                "https://seekingalpha.com/market-news/consumer": "consumer",
                "https://seekingalpha.com/market-news/budget-regulation": "budget-regulation",
                "https://seekingalpha.com/market-news/defense": "defense",
                "https://seekingalpha.com/market-news/on-the-move": "on-the-move",
                "https://seekingalpha.com/market-news/biotech-stocks": "biotech-stocks",
                "https://seekingalpha.com/market-news/buybacks": "buybacks",
                "https://seekingalpha.com/market-news/commodities": "commodities",
                "https://seekingalpha.com/market-news/cryptocurrency": "cryptocurrency",
                "https://seekingalpha.com/market-news/issuance": "issuance",
                "https://seekingalpha.com/market-news/dividend-funds": "dividend-funds",
                "https://seekingalpha.com/market-news/dividend-stocks": "dividend-stocks",
                "https://seekingalpha.com/market-news/earnings": "earnings",
                "https://seekingalpha.com/market-news/electric-vehicles": "electric-vehicles",
                "https://seekingalpha.com/market-news/financials": "financials",
                "https://seekingalpha.com/market-news/global": "global",
                "https://seekingalpha.com/market-news/healthcare": "healthcare",
                "https://seekingalpha.com/market-news/ipos": "ipos",
                "https://seekingalpha.com/market-news/interest-rates-stocks": "interest-rates-stocks",
                "https://seekingalpha.com/market-news/m-a": "m-a",
                "https://seekingalpha.com/market-news/us-economy": "us-economy",
                "https://seekingalpha.com/market-news/market-pulse": "market-pulse",
                "https://seekingalpha.com/market-news/nuclear": "nuclear",
                "https://seekingalpha.com/market-news/mlps": "mlps",
                "https://seekingalpha.com/market-news/gold": "gold",
                "https://seekingalpha.com/market-news/reits": "reits",
                "https://seekingalpha.com/market-news/notable-calls": "notable-calls",
                "https://seekingalpha.com/market-news/technology": "technology",
                "https://seekingalpha.com/market-news/tariffs": "tariffs",
                "http://seekingalpha.com/market-news/spacs": "spacs",
                "https://seekingalpha.com/market-news/magnificent-7-stocks": "magnificent-7-stocks",
            }

        pairs = list(endpoints_to_category.items())
        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()
        # page = 1

        print("starting scraping seekingalpha..")
        for idx in range(start_idx, len(pairs)):
            endpoint, category = pairs[idx]
            page = 1
            valid_urls = []
            try:
                headers = {
                    "accept": "application/json",
                    "accept-encoding": "gzip, deflate",
                    "accept-language": "en-US,en;q=0.9",
                    "referer": endpoint,
                    "sec-ch-ua": '"Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"',
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": '"Windows"',
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36",
                }
                while len(valid_urls) < limit_per_endpoint:
                    params = {
                        "fields[news]": "title,date,comment_count,content,disclosure,primaryTickers,secondaryTickers,tag,gettyImageUrl,publishOn",
                        "fields[tag]": "slug,name",
                        "filter[category]": f"market-news::{category}",
                        "filter[since]": 0,
                        "filter[until]": 0,
                        "include": "primaryTickers,secondaryTickers",
                        "isMounting": "true" if page == 1 else "false",
                        "lang": "en",
                        "page[size]": 25,
                        "page[number]": page,
                    }

                    # endpoint_html = await worker.fetch_html(endpoint)
                    response = await self.client.get(
                        API_URL, headers=headers, params=params
                    )
                    response.raise_for_status()
                    payload = response.json()

                    items = payload.get("data", [])
                    if not items:
                        break
                    # if not endpoint_html:
                    #     continue

                    # soup = BeautifulSoup(endpoint_html, "html.parser")
                    # # candidate_tags = soup.select("div.article-listing a.smallcard-title[href]")
                    # candidate_tags = soup.select(
                    #     'div[data-test-id="post-list"] h3[data-test-id="market-news-post-title"] > a[href]'
                    # )

                    for item in items:
                        if len(valid_urls) >= limit_per_endpoint:
                            break

                        # for a_tag in candidate_tags:
                        #     if len(valid_urls) >= limit_per_endpoint:
                        #         break

                        #     raw_href = (a_tag.get("href") or "").strip()
                        #     if not raw_href:
                        #         continue

                        #     url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                        #     parsed = urlparse(url)

                        #     if (
                        #         parsed.scheme not in ("http", "https")
                        #         or not parsed.netloc.endswith("seekingalpha.com")
                        #         or not parsed.path.startswith("/news/")
                        #         or url in seen_urls
                        #     ):
                        #         continue
                        raw_link = (item.get("links", {}).get("self") or "").strip()
                        if not raw_link:
                            continue

                        url = urljoin(BASE_URL, raw_link).split("#")[0].split("?")[0]
                        if not url or url in seen_urls:
                            continue

                        seen_urls.add(url)
                        valid_urls.append(url)
                        print(url)

                    total_pages = (
                        payload.get("meta", {}).get("page", {}).get("totalPages", 1)
                    )
                    if page >= total_pages:
                        break

                    page += 1

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(
                                article_url=url, worker=self.worker
                            )

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                "title": None,
                                "author": None,
                                "date": None,
                                "content": "",
                            }
                        if (
                            not record
                            or not record.get("title")
                            or not record.get("content")
                        ):
                            logger.warning(
                                "Skipping article due to missing title/content: %s", url
                            )
                            continue

                        results.append(
                            create_news_object(
                                {
                                    "source": "seekingalpha",
                                    "url": url,
                                    "title": record["title"],
                                    "author": record["author"],
                                    "date": record["date"],
                                    "content": record["content"],
                                }
                            )
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    ##################################################################################################
    ##################################################################################################
    ##################################################################################################
    ##################################################################################################
    ##################################################################################################
    #                       Now we will scrape websites requiring playwright                         #
    ##################################################################################################
    ##################################################################################################
    ##################################################################################################
    ##################################################################################################
    ##################################################################################################

class FinancialNewsScraperForAntibotSites:

    def __init__(self, worker: ChromiumCDPWorker):
        self.worker = worker

    async def scrape_constructionweek(
        self,
        # worker: ChromiumCDPWorker,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        # cdp_url: str = "http://localhost:9222",
    ) -> list[Any]:

        BASE_URL = "https://www.constructionweekonline.com"
        if endpoints is None:
            endpoints = [
                "https://www.constructionweekonline.com/business",
                "https://www.constructionweekonline.com/people",
                "https://www.constructionweekonline.com/projects-tenders",
                "https://property.constructionweekonline.com"
            ]

        excluded_prefixes = (
            "/news",
            "/business",
            "/projects",
            "/projects-tenders",
            "/people",
            "/opinion",
            "/tag",
            "/category",
            "/author",
            "/page",
        )

        results = []
        seen_urls = set()

        print("starting scraping constructionweek..")

        # async with async_playwright() as p:
        #     browser = await p.chromium.connect_over_cdp(cdp_url)
        #     if not browser.contexts:
        #         raise RuntimeError("No browser context found in Chrome CDP session.")

        #     context = browser.contexts[0]
        #     worker_page = await context.new_page()

        for endpoint in endpoints:
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                candidate_tags = soup.select(
                    'main#main div#leftblk article[id^="post-"] h2.entry-title a[href], '
                    'div[data-posts] article[data-post-id] h2.entry-title a[href]'
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)
                    path_parts = [p for p in parsed.path.split("/") if p]
                    normalized_path = parsed.path.rstrip("/").lower()

                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("constructionweekonline.com")
                        or len(path_parts) < 1
                        or normalized_path in excluded_prefixes
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(article_url=url, worker=self.worker)

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                "title": None,
                                "author": None,
                                "date": None,
                                "content": "",
                            }

                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "constructionweek",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    

    async def scrape_ndtvprofit(
            self,
            # worker: ChromiumCDPWorker,
            endpoints: list[str] = None,
            limit_per_endpoint: int = 5,
            batch_size: int = 2,
            delay: float = 5.0,
            # cdp_url: str = "http://localhost:9222",
        ) -> list[Any]:

        BASE_URL = "https://www.ndtvprofit.com"
        if endpoints is None:
            endpoints = [
                    "https://www.ndtvprofit.com/all-market-news",
                    "https://www.ndtvprofit.com/business",
                    "https://www.ndtvprofit.com/economy",
                    "https://www.ndtvprofit.com/topic/research-reports"
                ]

        results = []
        seen_urls = set()

        print("starting scraping ndtvprofit..")

        # async with async_playwright() as p:
        #     browser = await p.chromium.connect_over_cdp(cdp_url)
        #     if not browser.contexts:
        #         raise RuntimeError("No browser context found in Chrome CDP session.")

        #     context = browser.contexts[0]
        #     worker_page = await context.new_page()

        for endpoint in endpoints:
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                candidate_tags = soup.select('a[class*="_articleTitle"][href]')

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)
                    path_parts = [p for p in parsed.path.split("/") if p]
                    normalized_path = parsed.path.rstrip("/").lower()

                    if (
                            parsed.scheme not in ("http", "https")
                            or not parsed.netloc.endswith("ndtvprofit.com")
                            or not parsed.path.split("-")[-1].isdigit()
                            or url in seen_urls
                        ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(article_url=url, worker=self.worker)

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                    "title": None,
                                    "author": None,
                                    "date": None,
                                    "content": "",
                                }
                            
                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                                create_news_object({
                                    "source": "ndtvprofit",
                                    "url": url,
                                    "title": record["title"],
                                    "author": record["author"],
                                    "date": record["date"],
                                    "content": record["content"],
                                })
                            )

                    if i + batch_size < len(valid_urls):
                        print(
                                f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                            )
                        await asyncio.sleep(delay)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_energeticaindia(
        self,
        # worker: ChromiumCDPWorker,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        checkpoint: EndpointCheckpointStore | None = None
        # cdp_url: str = "http://localhost:9222",
    ) -> list[Any]:

        BASE_URL = "https://www.energetica-india.net"
        SITE_NAME = "energeticaindia"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints = [
                "https://www.energetica-india.net/news/training-and-education",
                "https://www.energetica-india.net/news/standards-and-certifications",
                "https://www.energetica-india.net/news/solar-manufacturing",
                "https://www.energetica-india.net/news/smart-grid-transmission-and-distribution",
                "https://www.energetica-india.net/news/renewable-energy/wind-power",
                "https://www.energetica-india.net/news/renewable-energy/thermal-solar",
                "https://www.energetica-india.net/news/renewable-energy/solar-pv",
                "https://www.energetica-india.net/news/renewable-energy/other-renewables",
                "https://www.energetica-india.net/news/renewable-energy/ocean-energy",
                "https://www.energetica-india.net/news/renewable-energy/hydropower",
                "https://www.energetica-india.net/news/renewable-energy/hydrogen-fuel-cells",
                "https://www.energetica-india.net/news/renewable-energy/geothermal",
                "https://www.energetica-india.net/news/renewable-energy/concentrated-solar",
                "https://www.energetica-india.net/news/renewable-energy/biomass",
                "https://www.energetica-india.net/news/power-research-and-development",
                "https://www.energetica-india.net/news/policies-and-regulations",
                "https://www.energetica-india.net/news/other-energy-applications/sustainable-transport",
                "https://www.energetica-india.net/news/other-energy-applications/sustainable-building",
                "https://www.energetica-india.net/news/other-energy-applications/rural-electrification",
                "https://www.energetica-india.net/news/other-energy-applications/lighting",
                "https://www.energetica-india.net/news/other-energy-applications/cooking",
                "https://www.energetica-india.net/news/middle-east-market",
                "https://www.energetica-india.net/news/investment-and-trading",
                "https://www.energetica-india.net/news/energy-storage",
                "https://www.energetica-india.net/news/energy-efficiency",
                "https://www.energetica-india.net/news/conventional-energy/thermal-power-plants",
                "https://www.energetica-india.net/news/conventional-energy/gen-sets",
                "https://www.energetica-india.net/news/conventional-energy/exploration",
                "https://www.energetica-india.net/news/conventional-energy/cogeneration",
                "https://www.energetica-india.net/news/ccs-and-emissions-trading",
                "https://www.energetica-india.net/news/business"
            ]

        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("starting scraping energetica india..")

        # async with async_playwright() as p:
        #     browser = await p.chromium.connect_over_cdp(cdp_url)
        #     if not browser.contexts:
        #         raise RuntimeError("No browser context found in Chrome CDP session.")

        #     context = browser.contexts[0]
        #     worker_page = await context.new_page()

        # for endpoint in endpoints:
        for idx in range(start_idx, len(endpoints)):
            endpoint = endpoints[idx]
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                candidate_tags = soup.select("div.main_grid_center div.noticia p.title_noticia a[href]")

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    if (
                        parsed.scheme not in ("http", "https")
                        or "/news/" not in parsed.path
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(
                                article_url=url, worker=self.worker
                            )

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                "title": None,
                                "author": None,
                                "date": None,
                                "content": "",
                            }

                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "energeticaindia",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    async def scrape_newsbytesapp(
        self,
        # worker: ChromiumCDPWorker,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 5.0,
        # cdp_url: str = "http://localhost:9222",
    ) -> list[Any]:

        BASE_URL = "https://www.newsbytesapp.com"
        if endpoints is None:
            endpoints = [
                "https://www.newsbytesapp.com/news/business"
            ]

        results = []
        seen_urls = set()

        print("starting scraping newsbytesapp..")

        # async with async_playwright() as p:
        #     browser = await p.chromium.connect_over_cdp(cdp_url)
        #     if not browser.contexts:
        #         raise RuntimeError("No browser context found in Chrome CDP session.")

        #     context = browser.contexts[0]
        #     worker_page = await context.new_page()

        for endpoint in endpoints:
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                candidate_tags = soup.select(
                    "main div.p-listing-figure a[href], main div.d-list h2 > a.title[href]"
                )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("newsbytesapp.com")
                        or not parsed.path.endswith(("/story", "/tldr"))
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(
                                article_url=url, worker=self.worker
                            )

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                "title": None,
                                "author": None,
                                "date": None,
                                "content": "",
                            }

                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "newsbytesapp",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_businessstandard(
        self,
        # worker: ChromiumCDPWorker,
        endpoints: list[str] = None,
        limit_per_endpoint: int = 5,
        batch_size: int = 2,
        delay: float = 1.0,
        # cdp_url: str = "http://localhost:9222",
    ) -> list[Any]:

        BASE_URL = "https://www.business-standard.com"
        if endpoints is None:
            endpoints = [
                "https://www.business-standard.com/markets/news",
                "https://www.business-standard.com/markets/ipo",
                "https://www.business-standard.com/markets/stock-market-news",
                "https://www.business-standard.com/markets/commodities",
                "https://www.business-standard.com/markets/cryptocurrency",
                "https://www.business-standard.com/markets/mutual-fund",
                "https://www.business-standard.com/economy",
                "https://www.business-standard.com/companies/quarterly-results",
                "https://www.business-standard.com/companies/start-ups",
                "https://www.business-standard.com/companies/news"
            ]

        results = []
        seen_urls = set()

        print("starting scraping business standard..")
        for endpoint in endpoints:
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                # candidate_tags = soup.select("div.article-listing a.smallcard-title[href]")
                candidate_tags = soup.select("div.cardlist a.smallcard-title[href]")

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    if (
                        parsed.scheme not in ("http", "https")
                        or not parsed.netloc.endswith("business-standard.com")
                        or not parsed.path.endswith(".html")
                        or url in seen_urls
                    ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(
                                article_url=url, worker=self.worker
                            )

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                "title": None,
                                "author": None,
                                "date": None,
                                "content": "",
                            }

                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                            create_news_object({
                                "source": "business standard",
                                "url": url,
                                "title": record["title"],
                                "author": record["author"],
                                "date": record["date"],
                                "content": record["content"],
                            })
                        )

                    if i + batch_size < len(valid_urls):
                        print(
                            f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                        )
                        await asyncio.sleep(delay)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        return results

    async def scrape_economictimes(
            self,
            # worker: ChromiumCDPWorker,
            endpoints: list[str] = None,
            limit_per_endpoint: int = 5,
            batch_size: int = 2,
            delay: float = 5.0,
            checkpoint: EndpointCheckpointStore | None = None
            # cdp_url: str = "http://localhost:9222",
        ) -> list[Any]:

        BASE_URL = "https://economictimes.indiatimes.com"
        SITE_NAME = "economictimes"
        start_idx = await checkpoint.get_start_index(site_key=SITE_NAME)

        if endpoints is None:
            endpoints = [
                    "https://economictimes.indiatimes.com/news/economy/articlelist/1286551815.cms",
                    "https://economictimes.indiatimes.com/markets/stocks/earnings/news",
                    "https://economictimes.indiatimes.com/markets/stocks/stock-watch/articlelist/81776766.cms",
                    "https://economictimes.indiatimes.com/markets/stocks/news",
                    "https://economictimes.indiatimes.com/markets/stocks/recos",
                    "https://economictimes.indiatimes.com/markets/ipo",
                    "https://economictimes.indiatimes.com/markets/commodities/news",
                    "https://economictimes.indiatimes.com/markets/us-stocks/news",
                    "https://economictimes.indiatimes.com/markets/forex/forexnews",
                    "https://economictimes.indiatimes.com/markets/digital-real-estate/realty-news/articlelist/121976877.cms",
                    "https://economictimes.indiatimes.com/news/economy/infrastructure",
                    "https://economictimes.indiatimes.com/news/economy/indicators",
                    "https://economictimes.indiatimes.com/news/economy/policy",
                    "https://economictimes.indiatimes.com/industry/auto/auto-news/articlelist/64829342.cms",
                    "https://economictimes.indiatimes.com/industry/auto/cars-uvs/articlelist/64829336.cms",
                    "https://economictimes.indiatimes.com/industry/auto/two-wheelers-three-wheelers/articlelist/64829323.cms",
                    "https://economictimes.indiatimes.com/industry/auto/lcv-hcv/articlelist/64829321.cms",
                    "https://economictimes.indiatimes.com/industry/auto/auto-components/articlelist/64829316.cms",
                    "https://economictimes.indiatimes.com/industry/auto/tyres/articlelist/64829311.cms",
                    "https://economictimes.indiatimes.com/industry/banking/finance/banking",
                    "https://economictimes.indiatimes.com/industry/banking-/-finance/banking",
                    "https://economictimes.indiatimes.com/industry/banking/finance/insure/articlelist/58456919.cms",
                    "https://economictimes.indiatimes.com/industry/cons-products/durables",
                    "https://economictimes.indiatimes.com/industry/cons-products/electronics",
                    "https://economictimes.indiatimes.com/industry/cons-products/fashion-/-cosmetics-/-jewellery",
                    "https://economictimes.indiatimes.com/industry/cons-products/fmcg",
                    "https://economictimes.indiatimes.com/industry/cons-products/food",
                    "https://economictimes.indiatimes.com/industry/cons-products/garments-/-textiles",
                    "https://economictimes.indiatimes.com/industry/cons-products/liquor",
                    "https://economictimes.indiatimes.com/industry/cons-products/paints",
                    "https://economictimes.indiatimes.com/industry/cons-products/tobacco",
                    "https://economictimes.indiatimes.com/industry/energy/power",
                    "https://economictimes.indiatimes.com/industry/energy/oil-gas",
                    "https://economictimes.indiatimes.com/industry/renewables/solar-energy",
                    "https://economictimes.indiatimes.com/industry/renewables/wind-energy",
                    "https://economictimes.indiatimes.com/industry/renewables/policy-and-regulations",
                    "https://economictimes.indiatimes.com/industry/renewables/hybrid-power",
                    "https://economictimes.indiatimes.com/industry/renewables/electric-vehicles",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/construction",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/engineering",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/cement",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/chem-/-fertilisers",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/metals-mining",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/packaging",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/paper-/-wood-/-glass/-plastic/-marbles",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/petrochem",
                    "https://economictimes.indiatimes.com/industry/indl-goods/svs/steel",
                    "https://economictimes.indiatimes.com/industry/healthcare-/-biotech/biotech",
                    "https://economictimes.indiatimes.com/industry/healthcare/biotech/healthcare",
                    "https://economictimes.indiatimes.com/industry/healthcare/biotech/pharmaceuticals",
                    "https://economictimes.indiatimes.com/industry/services/advertising",
                    "https://economictimes.indiatimes.com/industry/services/consultancy-/-audit",
                    "https://economictimes.indiatimes.com/industry/services/education",
                    "https://economictimes.indiatimes.com/industry/services/hotels-/-restaurants",
                    "https://economictimes.indiatimes.com/industry/services/property-/-cstruction",
                    "https://economictimes.indiatimes.com/industry/services/retail",
                    "https://economictimes.indiatimes.com/industry/services/travel",
                    "https://economictimes.indiatimes.com/industry/media-/-entertainment/entertainment",
                    "https://economictimes.indiatimes.com/industry/media-/-entertainment/media",
                    "https://economictimes.indiatimes.com/industry/transportation/railways",
                    "https://economictimes.indiatimes.com/industry/transportation/airlines-/-aviation",
                    "https://economictimes.indiatimes.com/industry/transportation/shipping-/-transport",
                    "https://economictimes.indiatimes.com/industry/transportation/roadways/articlelist/58456933.cms",
                    "https://economictimes.indiatimes.com/tech/information-tech",
                    "https://economictimes.indiatimes.com/tech/technology",
                    "https://economictimes.indiatimes.com/tech/startups",
                    "https://economictimes.indiatimes.com/tech/funding",
                    "https://economictimes.indiatimes.com/world/business"
                ]
        

        if start_idx >= len(endpoints):
            await checkpoint.clear(SITE_NAME)
            start_idx = 0

        results = []
        seen_urls = set()

        print("starting scraping economic times(india times)..")
        # for endpoint in endpoints:
        for idx in range(start_idx, len(endpoints)):
            endpoint = endpoints[idx]
            try:
                endpoint_html = await self.worker.fetch_html(endpoint)
                if not endpoint_html:
                    continue

                soup = BeautifulSoup(endpoint_html, "html.parser")
                # candidate_tags = soup.select("div.article-listing a.smallcard-title[href]")
                candidate_tags = soup.select(
                        'section#pageContent div.eachStory h3 > a[href$=".cms"], '
                        'section#listingLeftSection a.oneRowArticleTitle[href$=".cms"], '
                        'section#news a[class*="NewsSection_featuredArticle"][href$=".cms"], '
                        'section#news a[class*="NewsSection_gridArticle"][href$=".cms"], '
                        'div.eachStory h3 > a[href$=".cms"], '
                        'div.eachStory > span[href$=".cms"], '
                        'div.story-box div.desc h4 > a[href$=".cms"]'
                    )

                valid_urls = []
                for a_tag in candidate_tags:
                    if len(valid_urls) >= limit_per_endpoint:
                        break

                    raw_href = (a_tag.get("href") or "").strip()
                    if not raw_href:
                        continue

                    url = urljoin(BASE_URL, raw_href).split("#")[0].split("?")[0]
                    parsed = urlparse(url)

                    if (
                            parsed.scheme not in ("http", "https")
                            or not parsed.netloc.endswith("indiatimes.com")
                            or "/articleshow/" not in parsed.path
                            or url in seen_urls
                        ):
                        continue

                    seen_urls.add(url)
                    valid_urls.append(url)
                    print(url)

                for i in range(0, len(valid_urls), batch_size):
                    batch = valid_urls[i : i + batch_size]

                    for url in batch:
                        try:
                            # article_html = await worker.fetch_html(url=url)
                            record = await extract_article_data(
                                    article_url=url, worker=self.worker
                                )

                        except Exception as e:
                            print(f"Extraction failed for {url}: {e}")
                            record = {
                                    "title": None,
                                    "author": None,
                                    "date": None,
                                    "content": "",
                                }

                        if not record or not record.get("title") or not record.get("content"):
                            logger.warning("Skipping article due to missing title/content: %s", url)
                            continue

                        results.append(
                                create_news_object({
                                    "source": "economictimes",
                                    "url": url,
                                    "title": record["title"],
                                    "author": record["author"],
                                    "date": record["date"],
                                    "content": record["content"],
                                })
                            )

                    if i + batch_size < len(valid_urls):
                        print(
                                f"Sleeping for {delay}s after fetching {len(batch)} articles..."
                            )
                        await asyncio.sleep(delay)

                await checkpoint.mark_completed(site_key=SITE_NAME, index=idx)

            except PlaywrightError as e:
                print(f"Error accessing endpoint {endpoint}: {e}")

        await checkpoint.clear(site_key=SITE_NAME)
        return results

    # async def scrape_antibot_websites(
    #     self,
    #     endpoints: list[str] = None,
    #     limit_per_endpoint: int = 5,
    #     batch_size: int = 2,
    #     delay: float = 5.0,
    # ) -> list[Any]:
    #     """
    #     Scrape Anti-Bot websites using playwright
    #     """


# Example usage:
if __name__ == "__main__":

    async def main():
        cdp_url = "http://localhost:9222"
        async with ChromiumCDPWorker(cdp_url=cdp_url) as worker:

            scraper = FinancialNewsScraperForAntibotSites(worker=worker)
            news_data = await scraper.scrape_economictimes(limit_per_endpoint=1)
            print(news_data)

        # for idx, item in enumerate(news_data, 1):
        #     # print(item)
        #     print(json.dumps(item, ensure_ascii=False, indent=2))
            # print(f"[{idx}] {item['title']}")
            # print(f"Time: {item['published_time']} | URL: {item['url']}")
            # print(f"Full Content Snippet:\n{item['content'][:400]}...\n" + "-"*60)
            # print("News data: \n")
            # print("URL: ", item["url"], "\n")
            # print("Content: ", item["content"], "\n")

    asyncio.run(main())
