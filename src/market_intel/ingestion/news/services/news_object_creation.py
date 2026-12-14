from typing import Any, Literal
from datetime import datetime, timezone
import logging

from src.market_intel.ingestion.news.base import RawNewsItem, RawBrokerReportItem, RawCompanyFilingsItem, RawSocialPostItem


logger = logging.getLogger(__name__)

SourceType = Literal[
    "news_article",
    "exchange_announcement",
    "broker_report",
    "social_post",
]

def create_news_object(data: dict, raw_type: SourceType = "news_article") -> RawNewsItem | RawBrokerReportItem | RawCompanyFilingsItem | RawSocialPostItem:
    if raw_type == "news_article":
        return RawNewsItem(
            source=data["source"],
            url=data["url"],
            author=data["author"],
            title=data["title"],
            content=data["content"],
            published_at=data["date"],
            received_at=datetime.now(timezone.utc)
        )

    # I will do the others as well later

