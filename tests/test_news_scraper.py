import asyncio
import json
import re
from bs4 import BeautifulSoup
import trafilatura
from patchright.async_api import async_playwright
from src.market_intel.ingestion.news.workers.chrome_cdp_worker import ChromeCDPWorker
# from patch.async_api import async_playwright
# from curl_cffi.requests import AsyncSession

# async def extract_article_links(endpoint: str) -> list[str]:



async def extract_article_metadata(url: str) -> dict:
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            channel="chrome",
            headless=False,
            args=[
                "--window-position=-32000,-32000",
                "--window-size=1920,1080",
            ],
        )
        context = await browser.new_context(no_viewport=True)
        page = await context.new_page()

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_selector("article, main, h1", timeout=15000)
        except Exception:
            debug_title = await page.title()
            await browser.close()
            return {
                "title": None,
                "author": None,
                "published_date": None,
                "debug_page_title": debug_title,
            }

        html_content = await page.content()
        await browser.close()

    soup = BeautifulSoup(html_content, "html.parser")
    data = {"title": None, "author": None, "published_date": None}

    # 1. JSON-LD Schema (Handles nested @graph, list @types, and string/list/dict authors)
    article_types = {
        "NewsArticle",
        "Article",
        "BlogPosting",
        "ReportageNewsArticle",
        "AnalysisNewsArticle",
    }
    for script in soup.find_all("script", type="application/ld+json"):
        if not script.string:
            continue
        try:
            ld_data = json.loads(script.string)
            candidates = ld_data if isinstance(ld_data, list) else [ld_data]
            items = []
            for entry in candidates:
                if isinstance(entry, dict):
                    items.extend(entry.get("@graph", [entry]))

            for item in items:
                if not isinstance(item, dict):
                    continue
                raw_type = item.get("@type", [])
                types = set(raw_type) if isinstance(raw_type, list) else {raw_type}
                if types & article_types:
                    data["title"] = data["title"] or item.get("headline") or item.get("name")
                    data["published_date"] = (
                        data["published_date"]
                        or item.get("datePublished")
                        or item.get("dateCreated")
                    )

                    author_info = item.get("author")
                    if isinstance(author_info, str):
                        data["author"] = data["author"] or author_info
                    elif isinstance(author_info, dict):
                        data["author"] = data["author"] or author_info.get("name")
                    elif isinstance(author_info, list):
                        names = [
                            a.get("name") if isinstance(a, dict) else a
                            for a in author_info
                            if a
                        ]
                        names = [n for n in names if isinstance(n, str)]
                        if names:
                            data["author"] = data["author"] or ", ".join(names)
        except (json.JSONDecodeError, TypeError):
            continue

    # 2. Expanded Meta Tag Fallbacks (Open Graph, Dublin Core, Sailthru, Parsely)
    if not data["title"]:
        for selector in [
            ("meta", {"property": "og:title"}),
            ("meta", {"name": "twitter:title"}),
            ("meta", {"name": "sailthru.title"}),
        ]:
            tag = soup.find(*selector)
            if tag and tag.get("content"):
                data["title"] = tag["content"].strip()
                break

    if not data["author"]:
        for selector in [
            ("meta", {"name": "author"}),
            ("meta", {"property": "article:author"}),
            ("meta", {"name": "byl"}),
            ("meta", {"name": "dc.creator"}),
            ("meta", {"name": "parsely-author"}),
            ("meta", {"name": "sailthru.author"}),
        ]:
            tag = soup.find(*selector)
            if tag and tag.get("content") and not tag["content"].startswith("http"):
                data["author"] = re.sub(r"^By\s+", "", tag["content"].strip(), flags=re.I)
                break

    if not data["published_date"]:
        for selector in [
            ("meta", {"property": "article:published_time"}),
            ("meta", {"property": "og:published_time"}),
            ("meta", {"name": "pubdate"}),
            ("meta", {"name": "publishdate"}),
            ("meta", {"name": "date"}),
            ("meta", {"name": "dc.date.issued"}),
            ("meta", {"name": "parsely-pub-date"}),
            ("meta", {"itemprop": "datePublished"}),
        ]:
            tag = soup.find(*selector)
            if tag and tag.get("content"):
                data["published_date"] = tag["content"].strip()
                break

    # 3. Direct HTML DOM Parsing Fallback
    header = soup.find("header", class_="entry-header") or soup.find("article") or soup

    if not data["title"]:
        h1 = header.find("h1", class_="entry-title") or header.find("h1") or soup.find("h1")
        if h1:
            data["title"] = h1.get_text(strip=True)

    if not data["author"]:
        author_el = (
            header.select_one('[rel="author"], [itemprop="author"], .author.vcard a, .byline a, .author-name')
            or soup.find("a", href=re.compile(r"/author/|/writer/|/journalist/|/staff/"))
        )
        if author_el:
            data["author"] = re.sub(r"^By\s+", "", author_el.get_text(strip=True), flags=re.I)

    if not data["published_date"]:
        time_tag = header.find("time", class_="published") or header.find("time") or soup.find("time")
        if time_tag:
            data["published_date"] = time_tag.get("datetime") or time_tag.get_text(strip=True)

    # 4. Trafilatura Universal Fallback (Only runs if any field is still missing)
    if not all(data.values()):
        traf_meta = trafilatura.extract_metadata(html_content, default_url=url)
        if traf_meta:
            data["title"] = data["title"] or traf_meta.title
            data["author"] = data["author"] or traf_meta.author
            data["published_date"] = data["published_date"] or traf_meta.date

    return data

def _strip_tables_if_needed(html_str: str) -> str:
    """Removes <table> elements from HTML so tables never leak into body or title."""
    soup = BeautifulSoup(html_str, "html.parser")
    for table in soup.find_all("table"):
        table.decompose()
    return str(soup)

def extract_article_data(article_url: str, strip_html_tables: bool = True) -> dict:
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
        downloaded = trafilatura.fetch_url(article_url)
        if downloaded:
            html_input = (
                _strip_tables_if_needed(downloaded) if strip_html_tables else downloaded
            )
            # bare_extraction returns a Document object with text and metadata attributes
            doc = trafilatura.bare_extraction(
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
                    "title": data.get("title"),
                    "author": data.get("author"),
                    "date": data.get("date"),
                    "content": data.get("text", ""),
                }
    except Exception as e:
        print(f"Trafilatura extraction failed for {article_url}: {e}")

    return empty_result

# Explicitly use the cloudscraper-enabled metadata extraction
# if __name__ == "__main__":
#     async def main():
#         article_url = "https://www.constructionweekonline.in/"
#         result = await extract_article_metadata(article_url)
#         print(json.dumps(result, indent=2))

#     asyncio.run(main())

# if __name__ == "__main__":
#     result = extract_article_data("https://www.constructionweekonline.in/")
#     print(json.dumps(result, ensure_ascii=False, indent=2))