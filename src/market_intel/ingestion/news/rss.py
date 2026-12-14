import asyncio
import feedparser
import httpx
from datetime import datetime, timezone
from bs4 import BeautifulSoup
from email.utils import parsedate_to_datetime
from src.market_intel.ingestion.news.base import RawNewsItem, BaseNewsConnector

class RSSConnector(BaseNewsConnector):
    "Fetch news articles from RSS feed"
    def __init__(self, source_name: str, feed_url: str, timeout: float = 15.0) -> None:
        super().__init__(source_name)
        self.feed_url = feed_url
        self.timeout = timeout

    @staticmethod
    def _parse_date(value: str | None) -> datetime | None: 
        if not value:
            return None
        try:
            dt = parsedate_to_datetime(value)
            if dt.tzinfo is None:
                return dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return None

    async def fetch(self) -> list[RawNewsItem]:
        # return await super().fetch()
        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            headers={"User-Agent": "ArthaGraph/0.1"}
        ) as client:
            response = await client.get(self.feed_url)
            response.raise_for_status()

        # the parsing part of the RSS/XML document by the feedparser 
        feed = await asyncio.to_thread(feedparser.parse, response.content)
        items: list[RawNewsItem] = []

        for entry in feed.entries:
            title = (entry.get("title") or "").strip()
            news_src = title.split("-")[-1]
            title = " ".join(title.split("-")[:-1])
            url = (entry.get("link") or "").strip()

            if not title or not url:
                continue

            published_at = self._parse_date(
                entry.get("published")
                or entry.get("updated")
            )

            # content = entry.get("summary") or entry.get("description")
            # if not content and entry.get("content"):
            #     content = entry["content"][0].get("value")

            # if content:
            #     soup = BeautifulSoup(str(content), "html.parser")
            #     content = soup.get_text(separator=" ").strip()
            
            # else:
            #     content = ""
            # It is seen that the description and title remain same with these RSS. So making it same as the title
            content = title

            items.append(
                RawNewsItem(
                    source=f"{self.source_name}:{news_src}",
                    url=url,
                    author=news_src,
                    title=title,
                    published_at=published_at,
                    content=content,
                )
            )
        return items