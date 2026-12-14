import asyncio
import logging


from src.market_intel.ingestion.scheduler import (
    JobRegistry,
    IngestionScheduler,
)

from src.market_intel.ingestion.news.services.register_jobs import JobRegistration


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():

    registry = JobRegistry()
    job_registration = await JobRegistration.create()
    try:
        # Create the job wrapper functions using your components.
        # Register all ingestion jobs.
        await job_registration.register_ingestion_jobs(
            registry=registry,
        )

        scheduler = IngestionScheduler(
            registry=registry,
            max_concurrent_jobs=3,
            poll_interval=1,
        )

        await scheduler.run_forever()

    except Exception as e:
        logger.error("Exception Occured: ", e)

    finally:
        await job_registration.aclose()


if __name__ == "__main__":
    asyncio.run(main())
