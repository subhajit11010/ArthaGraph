import ipaddress
import logging
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import Error as PlaywrightError

from src.market_intel.ingestion.browser_worker.browser.chromium_cdp_worker import (
    ChromiumCDPWorker
)

logger = logging.getLogger(__name__)

class FetchHTMLRequest(BaseModel):
    url: str = Field(..., min_length=1)
    wait_ms: int = Field(default=2500, ge=0, le=15000)


class FetchHTMLResponse(BaseModel):
    url: str
    html: str


def validate_url(url: str) -> None:
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(
            status_code=400,
            detail="Only HTTP and HTTPS URLs are allowed.",
        )

    if not parsed.hostname:
        raise HTTPException(
            status_code=400,
            detail="Invalid URL: hostname is missing.",
        )

    if parsed.username or parsed.password:
        raise HTTPException(
            status_code=400,
            detail="URLs containing embedded credentials are not allowed.",
        )

    hostname = parsed.hostname.lower().rstrip(".")

    if hostname in ("localhost", "localhost.localdomain"):
        raise HTTPException(
            status_code=400,
            detail="Localhost URLs are not allowed.",
        )

    try:
        ip = ipaddress.ip_address(hostname)

        if not ip.is_global:
            raise HTTPException(
                status_code=400,
                detail="Private, reserved, and local IP addresses are not allowed.",
            )

    except ValueError:
        # Hostname is not a literal IP address.
        if "." not in hostname:
            raise HTTPException(
                status_code=400,
                detail="Invalid hostname.",
            )


def create_router(worker: ChromiumCDPWorker) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/fetch-html",
        response_model=FetchHTMLResponse,
    )
    async def fetch_html(request: FetchHTMLRequest):

        validate_url(request.url)
        try:
            html = await worker.fetch_html(
                url=request.url,
                wait_ms=request.wait_ms,
            )

            if not html:
                raise HTTPException(
                    status_code=502,
                    detail="The browser returned empty HTML.",
                )

            return FetchHTMLResponse(
                url=request.url,
                html=html,
            )

        except HTTPException:
            raise

        except PlaywrightTimeoutError:
            logger.warning(
                "Navigation timed out for URL: %s",
                request.url,
            )

            raise HTTPException(
                status_code=504,
                detail="Browser navigation timed out.",
            )

        except PlaywrightError:
            logger.exception(
                "Playwright error while fetching URL: %s",
                request.url,
            )

            raise HTTPException(
                status_code=502,
                detail="Browser failed to fetch the requested page.",
            )

        except Exception:
            logger.exception(
                "Unexpected error while fetching URL: %s",
                request.url,
            )

            raise HTTPException(
                status_code=500,
                detail="Internal browser worker error.",
            )

    return router