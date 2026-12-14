import asyncio
import httpx
import logging
from typing import Any
from datetime import datetime, timezone
from dateutil import parser as date_parser
from dotenv import load_dotenv
from email.utils import parsedate_to_datetime
from src.market_intel.ingestion.news.base import RawNewsItem, BaseNewsConnector

logger = logging.getLogger(__name__)
# load_dotenv()

class NewsAPIConnector(BaseNewsConnector):
    "News ingestion connector for newsapi.org" # 1000 requests per day

    BASE_URL = "https://newsapi.org/v2"

    def __init__(
        self,
        source_name: str,
        api_key: str,
        query: str | None = None,
        category: str | None = None,
        country: str | None = "us",
        page_size: int = 100,
        timeout: float = 10.0,
    ) -> None:

        super().__init__(source_name)
        self.api_key = api_key
        self.query = query
        self.category = category
        self.country = country
        self.page_size = min(page_size, 100)  # NewsAPI max page size is 100
        self.timeout = timeout

    @staticmethod
    def _parse_date(date_str: str | None) -> datetime | None:
        if not date_str:
            return None
        try:
            # dt = parsedate_to_datetime(date_str)
            dt = date_parser.isoparse(date_str)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError) as exc:
            logger.warning("Failed to parse ISO datetime '%s': %s", date_str, exc)
            return None

    def _convert_article(self, article: dict[str, Any]) -> RawNewsItem | None:
        """Map a single NewsAPI article JSON dict to RawNewsItem."""
        title = article.get("title")
        url = article.get("url")
        if not title or title == "[Removed]" or not url:
            return None

        description = article.get("description", "")
        content_body = article.get("content", "")
        full_text = f"{description}\n\n{content_body}".strip() or None

        article_source = article.get("source", {}).get("name")
        if article_source:
            author = article_source
        combined_source = f"{self.source_name}:{article_source}" if article_source else self.source_name

        try:
            return RawNewsItem(source=combined_source, url=url, author=author, title=title, published_at=self._parse_date(article.get("publishedAt")), content=full_text)
        except ValueError as err:
            logger.warning("Skipping invalid article from %s: %s", url, err)
            return None

    async def fetch(self) -> list[RawNewsItem]:
        """Fetch articles from NewsAPI endpoints based on configuration."""
        headers = {
            "X-Api-Key": self.api_key,
            "User-Agent": "ArthaGraph/1.0",
        }
        if self.query and not self.category:
            endpoint = f"{self.BASE_URL}/everything"
            params = {
                "q": self.query,
                "pageSize": self.page_size,
                "sortBy": "publishedAt",
                "language": "en",
            }
        else:
            endpoint = f"{self.BASE_URL}/top-headlines"
            params: dict[str, Any] = {"pageSize": self.page_size}
            if self.query: 
                params["q"] = self.query
            if self.category:
                params["category"] = self.category
            if self.country and not self.category:
                params["country"] = self.country

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(endpoint, params=params, headers=headers)
                response.raise_for_status()
                data = response.json()

                if data.get("status") != "ok":
                    logger.error("NewsAPI returned non-ok status: %s", data.get("message"))
                    return []
                articles = data.get("articles", [])
                items: list[RawNewsItem] = []

                for article in articles:
                    item = self._convert_article(article=article)
                    items.append(item)
                return items

            except httpx.HTTPStatusError as exc:
                logger.error("HTTP error fetching from NewsAPI (%s): %s", exc.response.status_code, exc)
            except httpx.RequestError as exc:
                logger.error("Network error fetching from NewsAPI: %s", exc)
            except Exception as exc:
                logger.exception("Unexpected error in NewsAPI Connector: %s", exc)

            return []

# if __name__ == "__main__":
#     import os

#     async def main() -> None:
#         logging.basicConfig(level=logging.INFO)
#         api_key = os.getenv("NEWSAPI_API_KEY")

#         connector = NewsAPIConnector(
#             api_key=api_key,
#             query="Indian stock market",
#             source_name="NewsAPI-Macro",
#         )

#         news_items = await connector.fetch()
#         print(f"Fetched {len(news_items)} news items.")
#         for item in news_items[:5]:
#             # print(f"[{item.published_at}] {item.source} -> {item.title} ({item.url})")
#             # print(list(item.keys()))
#             print(item)

#     asyncio.run(main())
