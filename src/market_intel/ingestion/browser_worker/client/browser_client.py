import logging
import httpx
import asyncio



logger = logging.getLogger(__name__)

class BrowserClient:
    """
    HTTP client for communicating with the separate Browser Worker process.

    Provides the same fetch_html() interface as ChromiumCDPWorker,
    allowing existing FinancialNewsScraper connectors to remain unchanged.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8765",
        timeout: float = 45.0,
        max_concurrent: int = 2
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_concurrent = max_concurrent
        self._client: httpx.AsyncClient | None = None
        self._semaphore: asyncio.Semaphore | None = None

    async def __aenter__(self):
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout),
        )
        self._semaphore = asyncio.Semaphore(self.max_concurrent)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._client is not None:
            await self._client.aclose()
            self._client = None

        self._semaphore = None
        
    async def fetch_html(
        self,
        url: str,
        wait_ms: int = 2500,
    ) -> str:

        if self._client is None:
            raise RuntimeError(
                "BrowserClient is not initialized. "
                "Use it inside an async with block."
            )

        try:
            response = await self._client.post(
                "/api/v1/fetch-html",
                json={
                    "url": url,
                    "wait_ms": wait_ms,
                },
            )

            response.raise_for_status()
            data = response.json()
            return data["html"]

        except httpx.TimeoutException:
            logger.error(
                "Browser worker request timed out for URL: %s",
                url,
            )
            raise

        except httpx.HTTPStatusError as e:
            logger.error(
                "Browser worker returned HTTP %s for URL %s: %s",
                e.response.status_code,
                url,
                e.response.text,
            )
            raise

        except httpx.RequestError:
            logger.exception(
                "Could not communicate with browser worker for URL: %s",
                url,
            )
            raise

        except (ValueError, KeyError):
            logger.exception(
                "Invalid response received from browser worker for URL: %s",
                url,
            )
            raise

    async def health_check(self) -> dict:
        if self._client is None:
            raise RuntimeError(
                "BrowserClient is not initialized."
            )

        response = await self._client.get("/health")
        response.raise_for_status()
        return response.json()
