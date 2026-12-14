For your market-intelligence system, `social_feeds.py` will collect market-related posts from social platforms and public discussion sources, then pass them into your existing news-processing pipeline.

Unlike `exchange_announcements.py`, which collects official filings, or `broker_reports.py`, which collects investment research, `social_feeds.py` handles informal, fast-moving market information: company-related posts, analyst commentary, investor discussions, and reports of emerging events.

The key principle is that a social post is an unverified information source, not an established fact. Your system should track its origin, credibility, timestamp, and corroboration before allowing it to influence a trading signal.

## 1. How the pipeline will work

Social sources

Authorized platform APIs · Public discussion feeds · Licensed social-data providers

`ingestion/news/social_feeds.py`

Fetch posts, timestamps, author metadata, post IDs, engagement metrics, and URLs

Normalize and deduplicate

Standardize text and timestamps; detect reposts, repeated posts, and copied content

NLP and credibility analysis

Identify companies, detect events and sentiment, assess source history, and seek corroboration

Market-intelligence engine

Combine evidence with official filings, broker reports, graph exposure, and market-price confirmation

## 2. What should the response schema look like?

I recommend a social-specific ingestion schema. If you force social posts directly into `RawNewsItem`, you'll lose useful information such as repost counts, author identity, and post IDs.

Create `src/market_intel/ingestion/news/social_feeds.py`.

```
from dataclasses import dataclassfrom datetime import datetime@dataclass(slots=True)class RawSocialPost:    source: str    post_id: str    text: str    url: str    created_at: datetime | None = None    received_at: datetime | None = None    author_id: str | None = None    author_name: str | None = None    language: str | None = None    reply_count: int | None = None    repost_count: int | None = None    like_count: int | None = None    referenced_post_id: str | None = None    hashtags: list[str] | None = None    symbols: list[str] | None = None
```

Here is an illustrative response from a hypothetical social platform:

```

{
  "source": "example_social_api",
  "post_id": "post-98765",
  "text": "Example Corp reportedly won a major contract.",
  "url": "https://social.example/posts/post-98765",
  "created_at": "2026-10-22T14:30:00Z",
  "received_at": "2026-10-22T14:30:02Z",
  "author_id": "public-account-123",
  "author_name": "Market Observer",
  "language": "en",
  "reply_count": 12,
  "repost_count": 48,
  "like_count": 120,
  "referenced_post_id": null,
  "hashtags": ["ExampleCorp"],
  "symbols": ["EXMPL"]
}

```

These values are examples, not real posts or verified market information.

## 3. How will the connector actually fetch posts?

The connector needs a source adapter for each platform. There is no universal social-media API.

For example:

- X: use its authorized API endpoints and the access tier available to your account.
- Reddit: use the Reddit API under its applicable access and usage terms.
- StockTwits or other financial communities: use an authorized API or data provider where available.

Each adapter should handle authentication, pagination or cursors, rate limits, retries, and incremental retrieval. Don't assume every platform offers unrestricted historical access or real-time streaming.

The high-level implementation should look like this:

```
from datetime import datetime, timezonefrom typing import Protocolclass SocialSourceAdapter(Protocol):    async def fetch_posts(        self,        cursor: str | None = None,    ) -> list[RawSocialPost]:        """Fetch a batch of posts from one platform."""        ...def mark_received(post: RawSocialPost) -> RawSocialPost:    if post.received_at is None:        post.received_at = datetime.now(timezone.utc)    return post
```

This is an interface, not a complete live connector. The actual API request belongs in a platform-specific implementation, where you can map the provider's response into `RawSocialPost`.

I'd also persist the pagination cursor so that a restart doesn't unnecessarily fetch the same batch again.

## 4. What happens after fetching?

Your shared pipeline remains largely unchanged:

| Stage                  | Social-feed processing                                                           |
| ---------------------- | -------------------------------------------------------------------------------- |
| Ingestion              | Retrieve posts and source metadata                                               |
| Normalization          | Standardize text, timestamps, URLs, and identifiers                              |
| Deduplication          | Detect reposts and copied content across accounts and platforms                  |
| Entity extraction      | Identify companies, tickers, people, products, and commodities                   |
| Event classification   | Detect claims about contracts, earnings, acquisitions, outages, and other events |
| Credibility analysis   | Assess author history, original-source evidence, and independent corroboration   |
| Relationship detection | Link the claim to its entities and supporting evidence                           |
| Signal engine          | Combine social evidence with official news and actual market conditions          |

A crucial distinction: 100 reposts of one rumor are not 100 independent confirmations. Your deduplication and credibility components should identify the original claim and its propagation.

## 5. How social posts should influence your signal

Imagine a post claims that a company has won a large contract.

Your system should:

1. Extract the company and the alleged contract.
2. Classify it as an unverified contract claim.
3. Search for corroboration from an official exchange announcement, company filing, or credible news outlet.
4. Measure the novelty and spread of the claim without treating engagement as truth.
5. Check whether the stock exhibits unusual volume or price movement.
6. Generate a signal only under your configured evidence and risk rules.

Social data can help detect emerging stories early, but it can also contain rumors, coordinated promotion, bots, and misleading claims. Keep the source and verification status attached to each claim.

My recommendation: implement the `RawSocialPost` schema first. Then choose one platform with API access you can actually use and implement its adapter. Keep platform-specific authentication and response parsing separate from your shared normalization, NLP, and relationship-detection modules.




PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS entities (
    entity_uid       TEXT PRIMARY KEY,
    entity_name      TEXT NOT NULL,
    entity_type      TEXT NOT NULL,

    aliases          TEXT NOT NULL DEFAULT '[]',
    listings         TEXT NOT NULL DEFAULT '[]',
    identifiers      TEXT NOT NULL DEFAULT '{}',

    country_code     TEXT,
    description      TEXT,

    status           TEXT NOT NULL DEFAULT 'active'
                     CHECK (status IN ('active', 'inactive', 'merged')),

    created_at       TEXT NOT NULL DEFAULT
                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    updated_at       TEXT NOT NULL DEFAULT
                     (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),

    CHECK (json_valid(aliases)),
    CHECK (json_valid(listings)),
    CHECK (json_valid(identifiers)),
    CHECK (merged_into_uid IS NULL OR merged_into_uid <> entity_uid)
);

CREATE INDEX IF NOT EXISTS idx_entities_normalized_name
    ON entities(normalized_name);

CREATE INDEX IF NOT EXISTS idx_entities_type
    ON entities(entity_type);



| Capability | Purpose |
| :--- | :--- |
| Scheduling intervals | Decide how frequently each source runs |
| Enable/disable sources | Temporarily stop individual connectors |
| Priorities | Run important sources first |
| Concurrency control | Prevent excessive simultaneous requests |
| Rate limiting | Respect website/API request limits |
| Retry handling | Recover from temporary failures |
| Execution tracking | Record start time, end time, status and errors |
| Duplicate-run prevention | Prevent the same job from overlapping itself |



# TODO
1. create an explicit event which states what site published that news article/recommendation
2. 


# Prompts
1. I want to get the title, author and publication date of this kind of articles using beautifulsoup html parsing. Give me a function in python for that.
2. "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="C:\edge-debug-profile" -- for opening debugging version of edge