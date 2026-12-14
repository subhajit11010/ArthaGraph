from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
# import asyncio


@dataclass(slots=True) # this make the dataclass fixed and avoid typos
class RawNewsItem:
    source: str
    url: str
    author: str | None
    title: str
    content: str | None = None
    published_at: datetime | None = None
    received_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.received_at is None:
            self.received_at = datetime.now(timezone.utc)

        if not self.source.strip():
            raise ValueError("source cannot be empty")

        if not self.title.strip():
            raise ValueError("title cannot be empty")

@dataclass(slots=True)
class RawCompanyFilingsItem:
    source: str
    source_filing_id: str
    document_url: str
    file_type: str
    title: str
    ticker: str
    company_name: str
    published_at: datetime | None = None
    content: str | None = None
    received_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.received_at is None:
            self.received_at = datetime.now(timezone.utc)

        if not self.source.strip():
            raise ValueError("source cannot be empty")

        if not self.title.strip():
            raise ValueError("title cannot be empty")

@dataclass(slots=True)
class RawBrokerReportItem:
    """Ingestion representation of a broker research document or recommendation update."""

    source: str
    broker_name: str
    title: str
    url: str | None = None
    published_at: datetime | None = None
    received_at: datetime | None = None
    source_report_id: str | None = None
    ticker: str | None = None
    exchange: str | None = None
    content: str | None = None
    document_url: str | None = None
    content_type: str | None = None

    def __post_init__(self) -> None:
        if self.received_at is None:
            self.received_at = datetime.now(timezone.utc)

        if not self.source.strip():
            raise ValueError("source cannot be empty")

        if not self.broker_name.strip():
            raise ValueError("broker_name cannot be empty")

        if not self.title.strip():
            raise ValueError("title cannot be empty")

@dataclass(slots=True)
class RawSocialPostItem:
    "Ingestion of posts from different social feeds (may be a unverified source so assuming the return data to be impure)"
    pass



class BaseNewsConnector(ABC):
    """Interface for all news ingestion connectors."""

    def __init__(self, source_name: str) -> None:
        self.source_name = source_name

    @abstractmethod
    async def fetch(self) -> list[RawNewsItem]:
        """Fetch news items from this source."""
        raise NotImplementedError
