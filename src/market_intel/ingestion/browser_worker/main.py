import asyncio
import logging
import os
import uvicorn
from fastapi import FastAPI

from src.market_intel.ingestion.browser_worker.browser.chromium_cdp_worker import (
    ChromiumCDPWorker,
)
from src.market_intel.ingestion.browser_worker.api.routes import create_router

# Configs

CDP_URL = os.getenv(
    "BROWSER_CDP_URL",
    "http://127.0.0.1:9222",
)

API_HOST = "127.0.0.1"

API_PORT = int(
    os.getenv("BROWSER_WORKER_PORT", "8765")
)

logging.basicConfig(
    level=logging.INFO,
    format=(
        "%(asctime)s | "
        "%(levelname)s | "
        "%(name)s | "
        "%(message)s"
    ),
)

logger = logging.getLogger(__name__)


def create_app(worker: ChromiumCDPWorker) -> FastAPI:

    app = FastAPI(
        title="Financial News Browser Worker",
        description="Local browser service for financial news ingestion.",
        version="1.0.0",
    )

    # Register browser API routes.
    app.include_router(
        create_router(worker),
        prefix="/api/v1",
        tags=["Browser"],
    )

    @app.get("/health")
    async def health_check():

        browser_connected = (
            worker._browser is not None
            and worker._browser.is_connected()
        )

        return {
            "status": "healthy" if browser_connected else "unavailable",
            "browser_connected": browser_connected,
        }

    return app


async def main():

    logger.info("Starting Financial News Browser Worker...")
    logger.info("Connecting to Edge through CDP: %s", CDP_URL)

    async with ChromiumCDPWorker(cdp_url=CDP_URL) as worker:
        logger.info("Browser connection established successfully.")
        app = create_app(worker)
        config = uvicorn.Config(
            app=app,
            host=API_HOST,
            port=API_PORT,
            log_level="info",
            access_log=False,
        )

        server = uvicorn.Server(config)

        logger.info(
            "Browser Worker API running at http://%s:%s",
            API_HOST,
            API_PORT,
        )

        try:
            await server.serve()

        finally:
            logger.info("Shutting down Browser Worker API...")

    logger.info("Browser Worker stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        logger.info("Browser Worker interrupted by user.")
