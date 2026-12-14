from urllib.parse import urlparse
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright
import trafilatura
import asyncio

class ChromiumCDPWorker:
    """Reuses a single manually-opened Chromium Browser instance via DevTools Protocol."""

    def __init__(self, cdp_url: str = "http://localhost:9222"):
        self.cdp_url = cdp_url
        self._playwright = None
        self._browser = None
        self._context = None
        self._worker_page = None
        self._lock = asyncio.Lock()

    async def __aenter__(self):
        self._playwright = await async_playwright().start()
        try:
            self._browser = await self._playwright.chromium.connect_over_cdp(self.cdp_url)

            if not self._browser.contexts:
                raise RuntimeError("No browser context found. Make sure Microsoft Edge is running with --remote-debugging-port.")

            self._context = self._browser.contexts[0]
            # Reuse a single worker tab so we don't spawn dozens of tabs or browser windows
            self._worker_page = await self._context.new_page()
            return self
        
        except Exception:
            await self._playwright.stop()

            self._playwright = None
            self._browser = None
            self._context = None
            self._worker_page = None

            raise

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        # Close only the helper tab we created; leave the user's manually opened tabs intact
        if self._worker_page and not self._worker_page.is_closed():
            try:
                await self._worker_page.close()
            except Exception:
                pass
        if self._browser:
            try:
                await self._browser.close()  # Disconnects CDP client without killing Chrome
            except Exception:
                pass
        if self._playwright:
            await self._playwright.stop()

    @staticmethod
    def _normalize_host(url: str) -> str:
        host = urlparse(url).netloc.lower()
        return host[4:] if host.startswith("www.") else host
    
    def _find_existing_tab(self, article_url: str):
        """Optional: reuses an already-open tab on the same domain if one exists."""
        # target_host = self._normalize_host(article_url)
        target_host = urlparse(article_url).netloc.lower()
        for context in self._browser.contexts:
            for page in context.pages:
                if page == self._worker_page or page.is_closed():
                    continue
                try:
                    # page_host = urlparse(page.url).netloc.lower()
                    if target_host and self._normalize_host(page.url) == target_host:
                        return page
                except Exception:
                    continue
        return None

    async def fetch_html(self, url: str, wait_ms: int = 2500) -> str | None:
        async with self._lock:
            if self._browser is None or not self._browser.is_connected():
                raise RuntimeError("Browser connection is not available.")

            if self._context is None:
                raise RuntimeError("Browser context is not available.")
            
            if self._worker_page is None or self._worker_page.is_closed():
                self._worker_page = await self._context.new_page()

            page = self._worker_page
            # await page.bring_to_front()
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            # Brief pause for JS hydration / anti-bot checks to settle
            if wait_ms > 0:
                await page.wait_for_timeout(wait_ms)
            
            return await page.content()


# async def extract_article_data(worker: ChromiumCDPWorker, article_url: str) -> dict:
#     empty_result = {
#         "title": None,
#         "author": None,
#         "date": None,
#         "content": "",
#     }

#     try:
#         html_content = await worker.fetch_html(article_url)
#         if not html_content:
#             return empty_result

#         doc = trafilatura.bare_extraction(
#             html_content,
#             include_comments=False,
#             include_tables=False,
#             with_metadata=True,
#         )

#         if doc:
#             data = doc.as_dict() if hasattr(doc, "as_dict") else doc
#             title = data.get("title")
#             if isinstance(title, str):
#                 title = " ".join(title.split()) or None

#             return {
#                 "title": title,
#                 "author": data.get("author"),
#                 "date": data.get("date"),
#                 "content": data.get("text") or "",
#             }
#     except Exception as e:
#         print(f"Extraction failed for {article_url}: {e}")

#     return empty_result


# if __name__ == "__main__":
#     async def main():
#         urls = [
#             # "https://in.investing.com/news/commodities-news/goldman-is-out-with-its-2027-forecast-for-brent-oil-prices-5719242",
#             # "https://economictimes.indiatimes.com/industry/auto/auto-news/ashok-leyland-to-set-up-truck-plant-in-west-bengals-singur-says-union-minister-sukanta-majumdar/articleshow/136053797.cms",
#             # "https://seekingalpha.com/news/4675371-lockheed-martin-wins-153b-contract-boost-for-trident-ii-missile-work",
#             "https://www.constructionweekonline.com"
#         ]

#         async with ChromiumCDPWorker("http://localhost:9222") as worker:
#             for url in urls:
#                 result = await extract_article_data(worker, url)
#                 print(result["title"], "|", result["author"], "|", result["date"])

    
#     asyncio.run(main())