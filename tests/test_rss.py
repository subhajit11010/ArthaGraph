import asyncio
from src.market_intel.ingestion.news.rss import RSSConnector

async def main():
    rss = RSSConnector(
        source_name="Google News - Indian Stock Market",
        feed_url=(
            "https://news.google.com/rss/search"
            "?q=Indian+listed+companies+SEBI+announcement+when%3A1d"
            "&hl=en-IN&gl=IN&ceid=IN%3Aen"
        ),
    )

    articles = await rss.fetch()

    print(f"Fetched {len(articles)} articles\n")

    for article in articles[:5]:
        print("Title:", article.title)
        print("Published:", article.published_at)
        print("Received:", article.received_at)
        print("URL:", article.url)
        print("-" * 60)


if __name__ == "__main__":
    asyncio.run(main())
