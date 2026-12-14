import asyncio

from src.market_intel.ingestion.scheduler.job_config import IngestionJobConfig
from src.market_intel.ingestion.scheduler.job_registry import JobRegistry, RegisteredJob
from src.market_intel.ingestion.scheduler.job_runner import JobRunner


async def sample_ingestion():
    print("Fetching financial news...")
    await asyncio.sleep(2)
    return {
        "articles_fetched": 15
    }


async def main():
    config = IngestionJobConfig(
        name="sample_ingestion",
        interval_seconds=120,
        max_retries=2,
        retry_delay_seconds=3,
        timeout_seconds=30,
    )

    job = RegisteredJob(
        config=config,
        function=sample_ingestion,
    )
    runner = JobRunner()
    result = await runner.run(job)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())