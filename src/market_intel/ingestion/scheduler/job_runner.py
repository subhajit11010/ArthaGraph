import asyncio
import logging
import time

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .job_registry import RegisteredJob


logger = logging.getLogger(__name__)


@dataclass
class JobExecutionResult:
    """
    Represents the result of a single job execution.
    """

    job_name: str
    success: bool
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    attempts: int
    result: Any = None
    error: str | None = None


class JobRunner:
    """
    Executes registered ingestion jobs with retry,
    timeout and overlap protection.
    """

    def __init__(self):

        # Tracks currently executing jobs.
        self._running_jobs: set[str] = set()

        # Protects access to running job state.
        self._lock = asyncio.Lock()

    async def is_running(self, job_name: str) -> bool:
        """
        Check whether a particular job is currently executing.
        """

        async with self._lock:
            return job_name in self._running_jobs

    async def run(
        self,
        job: RegisteredJob,
    ) -> JobExecutionResult | None:
        """
        Execute a registered job.

        Returns None if the job is already running.
        """

        job_name = job.config.name

        # Atomically prevent overlapping executions.
        async with self._lock:

            if job_name in self._running_jobs:
                logger.warning(
                    "Skipping job '%s': previous execution is still running.",
                    job_name,
                )
                return None

            self._running_jobs.add(job_name)

        started_at = datetime.now(timezone.utc)
        start_time = time.monotonic()

        attempts = 0
        last_error = None
        final_result = None

        try:

            for attempt in range(job.config.max_retries + 1):

                attempts = attempt + 1

                try:

                    logger.info(
                        "Executing job '%s' (attempt %s/%s).",
                        job_name,
                        attempts,
                        job.config.max_retries + 1,
                    )

                    if job.config.timeout_seconds is not None:

                        final_result = await asyncio.wait_for(
                            job.function(),
                            timeout=job.config.timeout_seconds,
                        )

                    else:

                        final_result = await job.function()

                    finished_at = datetime.now(timezone.utc)
                    duration = time.monotonic() - start_time

                    logger.info(
                        "Job '%s' completed successfully in %.2f seconds.",
                        job_name,
                        duration,
                    )

                    return JobExecutionResult(
                        job_name=job_name,
                        success=True,
                        started_at=started_at,
                        finished_at=finished_at,
                        duration_seconds=duration,
                        attempts=attempts,
                        result=final_result,
                    )

                except asyncio.CancelledError:
                    raise

                except Exception as exc:
                    last_error = exc
                    logger.exception(
                        "Job '%s' failed on attempt %s.",
                        job_name,
                        attempts,
                    )

                    # Do not retry after the final attempt.
                    if attempts > job.config.max_retries:
                        break

                    if job.config.retry_delay_seconds > 0:
                        await asyncio.sleep(
                            job.config.retry_delay_seconds
                        )

            finished_at = datetime.now(timezone.utc)
            duration = time.monotonic() - start_time

            logger.error(
                "Job '%s' failed after %s attempts.",
                job_name,
                attempts,
            )

            return JobExecutionResult(
                job_name=job_name,
                success=False,
                started_at=started_at,
                finished_at=finished_at,
                duration_seconds=duration,
                attempts=attempts,
                error=str(last_error),
            )

        finally:

            # Always release the running-job state.
            async with self._lock:
                self._running_jobs.discard(job_name)
