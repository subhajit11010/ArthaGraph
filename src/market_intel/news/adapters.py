from typing import Any

from src.market_intel.ingestion.news.base import RawCompanyFilingsItem, RawBrokerReportItem, RawNewsItem
from src.market_intel.news.schema import IngestedItem

NON_METADATA_FIELDS = {
        "source",
        "title",
        "url",
        "published_at",
        "received_at",
        "content",
        "language",
    }


def adapt_rss_item(item: RawNewsItem) -> IngestedItem:
    """Convert an RSS connector record into the canonical news schema."""
    return IngestedItem(
        source=item.source,
        source_type="news_article",
        title=item.title,
        content=item.content,
        author=item.author,
        url=item.url,
        published_at=item.published_at,
        received_at=item.received_at,
        metadata={
            "ingestion_method": "rss",
        },
    )


def adapt_exchange_announcement(record: RawCompanyFilingsItem) -> IngestedItem:
    """Convert an exchange/filing record into the canonical news schema."""
    source = record.source or None
    title = record.title or None

    if not isinstance(source, str) or not source.strip():
        raise ValueError("Exchange record must contain a valid source")

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Exchange record must contain a valid title")

    url = record.document_url

    item_dict = {slot: getattr(record, slot) for slot in record.__slots__ if hasattr(record, slot)}
    metadata = {
        key: value
        for key, value in item_dict.items()
        if key not in NON_METADATA_FIELDS
    }
    metadata["ingestion_method"] = "exchange_announcement"

    return IngestedItem(
        source=source,
        source_type="exchange_announcement",
        title=title,
        content=record.content,
        url=url,
        published_at=record.published_at,
        received_at=record.received_at,
        language=None,
        metadata=metadata,
    )


def adapt_broker_report(record: RawBrokerReportItem) -> IngestedItem:
    """Convert a broker report record into the canonical news schema."""
    source = record.source
    title = record.title

    if not isinstance(source, str) or not source.strip():
        raise ValueError("Broker report must contain a valid source")

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Broker report must contain a valid title")

    url = record.url

    item_dict = {slot: getattr(record, slot) for slot in record.__slots__ if hasattr(record, slot)}
    metadata = {
        key: value
        for key, value in item_dict.items()
        if key not in NON_METADATA_FIELDS
    }
    metadata["ingestion_method"] = "broker_report"

    return IngestedItem(
        source=source,
        source_type="broker_report",
        title=title,
        content=record.content,
        url=url,
        published_at=record.published_at,
        received_at=record.received_at,
        language=None,
        metadata=metadata,
    )

def adapt_newsapi_article(record: RawNewsItem) -> IngestedItem:
    """Convert a broker report record into the canonical news schema."""
    source = record.source
    title = record.title

    if not isinstance(source, str) or not source.strip():
        raise ValueError("Broker report must contain a valid source")

    if not isinstance(title, str) or not title.strip():
        raise ValueError("Broker report must contain a valid title")

    url = record.url

    return IngestedItem(
        source=source,
        source_type="news_article",
        title=title,
        content=record.content,
        author=record.author,
        url=url,
        published_at=record.published_at,
        received_at=record.received_at,
        language=None,
        metadata={
            "ingestion_method": "news_api",
        },
    )

# def adapt_social_post(record: dict[str, Any]) -> IngestedItem:
#     """Convert a social post record into the canonical schema."""
#     source = record.get("source")
#     text = record.get("text")

#     if not isinstance(source, str) or not source.strip():
#         raise ValueError("Social post must contain a valid source")

#     if not isinstance(text, str) or not text.strip():
#         raise ValueError("Social post must contain non-empty text")

#     url = record.get("url")
#     source_item_id = record.get("source_item_id") or record.get("post_id")

#     known_fields = {
#         "source",
#         "text",
#         "url",
#         "published_at",
#         "created_at",
#         "received_at",
#         "source_item_id",
#         "post_id",
#         "language",
#     }

#     metadata = {
#         key: value
#         for key, value in record.items()
#         if key not in known_fields
#     }

#     return IngestedItem(
#         source=source,
#         item_type="social_post",
#         source_item_id=_build_source_id(
#             source=source,
#             source_item_id=source_item_id,
#             url=url,
#         ),
#         title=None,
#         text=text,
#         url=url,
#         published_at=record.get("published_at") or record.get("created_at"),
#         received_at=record.get("received_at"),
#         language=record.get("language"),
#         metadata=metadata,
#     )
