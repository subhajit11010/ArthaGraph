from bs4 import BeautifulSoup
import asyncio
import trafilatura
from trafilatura.settings import use_config

from src.market_intel.ingestion.news.workers.chrome_cdp_worker import ChromiumCDPWorker

def _build_trafilatura_config(max_connections: int = 10):
    cfg = use_config()
    cfg.set("DEFAULT", "MAX_CONNECTIONS", str(max_connections))
    return cfg


_TRAFILATURA_CONFIG = _build_trafilatura_config(max_connections=10)

def _strip_tables_if_needed(html_str: str) -> str:
    """Removes <table> elements from HTML so tables never leak into body or title."""
    soup = BeautifulSoup(html_str, "html.parser")
    for table in soup.find_all("table"):
        table.decompose()
    return str(soup)


async def extract_article_data(
    article_url: str,
    strip_html_tables: bool = True,
    worker: ChromiumCDPWorker | None = None,
) -> dict:
    """
    Uses trafilatura to extract clean article text along with its
    title, author, and publication date.
    """
    print("Entered content extraction phase....")
    empty_result = {
        "title": None,
        "author": None,
        "date": None,
        "content": "",
    }

    try:
        if worker is not None:
            downloaded = await worker.fetch_html(article_url)
            if not downloaded:
                return empty_result

        else:
            downloaded = await asyncio.to_thread(trafilatura.fetch_url, article_url, config=_TRAFILATURA_CONFIG)

        if downloaded:
            html_input = (
                _strip_tables_if_needed(downloaded)
                if strip_html_tables
                else downloaded
            )
            # bare_extraction returns a Document object with text and metadata attributes
            doc = await asyncio.to_thread(
                trafilatura.bare_extraction,
                html_input,
                include_comments=False,
                include_tables=False,
                with_metadata=True,
            )

            if doc:
                # Note: In trafilatura >= 2.0, doc is an object. Use .as_dict() or attributes.
                data = doc.as_dict() if hasattr(doc, "as_dict") else doc
                title = data.get("title")
                # Guard against multi-line / table-like strings sneaking into title
                if isinstance(title, str):
                    title = " ".join(title.split()) or None
                return {
                    "title": title,
                    "author": data.get("author"),
                    "date": data.get("date"),
                    "content": data.get("text", ""),
                }
    except Exception as e:
        print(f"Trafilatura extraction failed for {article_url}: {e}")

    return empty_result
