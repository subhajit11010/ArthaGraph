import asyncio
import logging
import time

from .job_registry import JobRegistry, RegisteredJob
from .job_runner import JobRunner
from .execution_tracker import ExecutionTracker


logger = logging.getLogger(__name__)


class IngestionScheduler:
    """
    Async scheduler for ingestion jobs.

    Responsibilities:
    - Schedule jobs using their configured intervals.
    - Respect job priorities.
    - Limit concurrent job execution.
    - Prevent duplicate execution of the same job.
    - Track execution history.
    - Support dynamically enabled/disabled jobs.
    - Skip missed execution intervals instead of creating catch-up bursts.
    """

    def __init__(
        self,
        registry: JobRegistry,
        runner: JobRunner | None = None,
        tracker: ExecutionTracker | None = None,
        max_concurrent_jobs: int = 3,
        poll_interval: float = 1.0,
    ):
        if max_concurrent_jobs < 1:
            raise ValueError("max_concurrent_jobs must be at least 1.")

        if poll_interval <= 0:
            raise ValueError("poll_interval must be greater than 0.")

        self.registry = registry
        self.runner = runner or JobRunner()
        self.tracker = tracker or ExecutionTracker()

        self.max_concurrent_jobs = max_concurrent_jobs
        self.poll_interval = poll_interval

        # Controls the maximum number of simultaneously executing jobs.
        self._semaphore = asyncio.Semaphore(max_concurrent_jobs)

        # Scheduling information, based on monotonic time.
        self._next_run: dict[str, float] = {}
        self._job_intervals: dict[str, float] = {}
        self._enabled_states: dict[str, bool] = {}

        # Jobs currently executing or waiting for a concurrency slot.
        self._pending_jobs: set[str] = set()

        # Background execution tasks.
        self._tasks: set[asyncio.Task] = set()

        self._stop_event = asyncio.Event()
        self._running = False


    async def run_forever(self):
        """
        Start the scheduler and keep it running until stop() is called.
        """

        if self._running:
            raise RuntimeError("Scheduler is already running.")

        self._running = True
        self._stop_event.clear()

        logger.info("Ingestion scheduler started.")

        try:
            while not self._stop_event.is_set():
                now = time.monotonic()

                # Synchronize scheduling information with the registry.
                self._sync_jobs(now)

                # Find and dispatch jobs that are due.
                await self._dispatch_due_jobs(now)

                # Wait until the next polling cycle or shutdown signal.
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.poll_interval,
                    )
                except asyncio.TimeoutError:
                    pass

        except asyncio.CancelledError:
            logger.info("Scheduler task was cancelled.")
            raise

        finally:
            self._running = False

            # If the scheduler itself was cancelled, cancel its job tasks.
            if not self._stop_event.is_set():
                for task in self._tasks:
                    task.cancel()

            if self._tasks:
                await asyncio.gather(
                    *self._tasks,
                    return_exceptions=True,
                )

            logger.info("Ingestion scheduler stopped.")

    async def stop(self, wait: bool = True):
        """
        Request scheduler shutdown.

        If wait=True, wait for currently dispatched jobs to finish.
        """

        logger.info("Scheduler shutdown requested.")

        self._stop_event.set()

        if wait and self._tasks:
            await asyncio.gather(
                *self._tasks,
                return_exceptions=True,
            )


    def _sync_jobs(self, now: float):
        """
        Synchronize scheduler state with the current job registry.

        Supports jobs registered, unregistered, enabled or disabled
        while the scheduler is running.
        """

        registered_jobs = self.registry.get_all()
        registered_names = set()
        new_immediate_idx = 0
        new_delayed_idx = 0

        for job in registered_jobs:
            config = job.config
            name = config.name

            registered_names.add(name)

            interval = config.interval_seconds
            enabled = config.enabled

            # Newly registered job.
            if name not in self._next_run:
                self._job_intervals[name] = interval
                self._enabled_states[name] = enabled

                if enabled and config.run_immediately:
                    self._next_run[name] = now + (new_immediate_idx * 3.0)
                    new_immediate_idx += 1
                else:
                    self._next_run[name] = now + 15.0 + (new_delayed_idx * 20.0)
                    new_delayed_idx += 1

                continue

            previous_interval = self._job_intervals[name]
            previous_enabled = self._enabled_states[name]

            # Interval changed while scheduler was running.
            if interval != previous_interval:
                self._job_intervals[name] = interval
                self._next_run[name] = now + interval

            # Job was disabled.
            if not enabled:
                self._next_run[name] = now + interval

            # Job was re-enabled.
            elif not previous_enabled:
                # Start a fresh interval instead of immediately
                # executing an accumulated missed schedule.
                self._next_run[name] = now + interval

            self._enabled_states[name] = enabled

        # Remove scheduling information for unregistered jobs.
        for name in list(self._next_run):
            if name not in registered_names:
                self._next_run.pop(name, None)
                self._job_intervals.pop(name, None)
                self._enabled_states.pop(name, None)



    async def _dispatch_due_jobs(self, now: float):
        """
        Find jobs whose scheduled execution time has arrived.

        Jobs are dispatched in descending priority order.
        """
        due_jobs: list[RegisteredJob] = []

        for job in self.registry.get_enabled():
            name = job.config.name
            next_run = self._next_run.get(name)
            if next_run is None or now < next_run:
                continue

            due_jobs.append(job)

        # Higher priority values execute first.
        due_jobs.sort(
            key=lambda job: (
                -job.config.priority,
                self._next_run.get(job.config.name, now),
                job.config.name,
            )
        )

        for job in due_jobs:
            name = job.config.name

            # Do not dispatch another execution of the same job.
            if name in self._pending_jobs:
                self._advance_schedule(name, now)
                continue

            if await self.runner.is_running(name):
                self._advance_schedule(name, now)
                continue

            # Reserve the job before creating its background task.
            self._pending_jobs.add(name)

            # Advance its next scheduled start time.
            self._advance_schedule(name, now)

            task = asyncio.create_task(
                self._execute_job(job),
                name=f"ingestion-job-{name}",
            )

            self._tasks.add(task)
            task.add_done_callback(self._on_task_done)

    def _advance_schedule(self, job_name: str, now: float):

        interval = self._job_intervals[job_name]
        next_run = self._next_run[job_name]

        if next_run <= now:
            missed_intervals = int((now - next_run) // interval) + 1
            next_run += missed_intervals * interval

        self._next_run[job_name] = next_run



    async def _execute_job(self, job: RegisteredJob):
        """
        Execute one job while respecting the concurrency limit.

        Execution history is recorded in SQLite.
        """

        job_name = job.config.name
        execution_id = None

        try:
            # Wait until a concurrency slot becomes available.
            async with self._semaphore:
                logger.info("Starting ingestion job: %s", job_name)

                # Record the execution only when it gets a slot.
                execution_id = await self.tracker.start_execution(
                    job_name
                )

                result = await self.runner.run(job)

                if result is None:
                    await self.tracker.mark_cancelled(
                        execution_id,
                        error="Execution skipped because the job was already running.",
                    )

                    logger.warning(
                        "Job execution skipped: %s",
                        job_name,
                    )
                    return

                await self.tracker.complete_execution(
                    execution_id,
                    result,
                )

                if result.success:
                    logger.info(
                        "Job completed successfully: %s | "
                        "Duration: %.2f seconds | Attempts: %d",
                        job_name,
                        result.duration_seconds,
                        result.attempts,
                    )
                else:
                    logger.error(
                        "Job failed: %s | Error: %s | Attempts: %d",
                        job_name,
                        result.error,
                        result.attempts,
                    )

        except asyncio.CancelledError:
            if execution_id is not None:
                await self.tracker.mark_cancelled(
                    execution_id,
                    error="Job execution was cancelled.",
                )

            logger.warning("Job execution cancelled: %s", job_name)
            raise

        except Exception:
            logger.exception(
                "Unexpected scheduler error while executing job: %s",
                job_name,
            )

            if execution_id is not None:
                try:
                    await self.tracker.mark_cancelled(
                        execution_id,
                        error="Unexpected scheduler execution error.",
                    )
                except Exception:
                    logger.exception(
                        "Could not update execution status for: %s",
                        job_name,
                    )

        finally:
            self._pending_jobs.discard(job_name)
            self._next_run[job_name] = time.monotonic() + self._job_intervals[job_name]


    # Managing the tasks ( TASK MANAGEMENT SECTION)
    def _on_task_done(self, task: asyncio.Task):
        """
        Remove completed background tasks from the task collection.
        """

        self._tasks.discard(task)

        if task.cancelled():
            return

        exception = task.exception()

        if exception is not None:
            logger.error(
                "Background job task raised an exception: %s",
                exception,
            )


    def is_running(self) -> bool:
        return self._running

    def get_pending_jobs(self) -> list[str]:
        return sorted(self._pending_jobs)

    def get_active_task_count(self) -> int:
        return len(self._tasks)
