import asyncio
import sqlite3
import uuid
import logging

from pathlib import Path
from datetime import datetime, timezone

from .job_runner import JobExecutionResult


logger = logging.getLogger(__name__)


class ExecutionTracker:
    """
    Persists ingestion job execution history using SQLite.
    """

    def __init__(self, db_path: str = "data/scheduler.db"):

        self.db_path = Path(db_path)

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._lock = asyncio.Lock()
        self._initialize_database()

    def _get_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=30,
        )

        conn.row_factory = sqlite3.Row
        return conn

    def _initialize_database(self):
        with self._get_connection() as conn:

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS job_executions (
                    execution_id TEXT PRIMARY KEY,
                    job_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    duration_seconds REAL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    error TEXT
                )
                """
            )

            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_job_executions_name_started

                ON job_executions(job_name, started_at DESC)
                """
            )

        logger.info(
            "Execution tracker database initialized: %s",
            self.db_path,
        )

    async def start_execution(
        self,
        job_name: str,
    ) -> str:
        """
        Create a RUNNING execution record.

        Returns the execution ID.
        """

        execution_id = str(uuid.uuid4())

        started_at = datetime.now(
            timezone.utc
        ).isoformat()

        async with self._lock:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    INSERT INTO job_executions (
                        execution_id,
                        job_name,
                        status,
                        started_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        execution_id,
                        job_name,
                        "running",
                        started_at,
                    ),
                )

        return execution_id

    async def complete_execution(
        self,
        execution_id: str,
        result: JobExecutionResult,
    ) -> None:
        """
        Update an execution record after completion.
        """

        status = (
            "success"
            if result.success
            else "failed"
        )

        async with self._lock:
            with self._get_connection() as conn:
                cursor = conn.execute(
                    """
                    UPDATE job_executions

                    SET
                        status = ?,
                        finished_at = ?,
                        duration_seconds = ?,
                        attempts = ?,
                        error = ?

                    WHERE execution_id = ?
                    """,
                    (
                        status,
                        result.finished_at.isoformat(),
                        result.duration_seconds,
                        result.attempts,
                        result.error,
                        execution_id,
                    ),
                )

                if cursor.rowcount == 0:
                    logger.warning(
                        "Execution record not found: %s",
                        execution_id,
                    )

    async def mark_cancelled(
        self,
        execution_id: str,
        error: str = "Execution cancelled.",
    ) -> None:
        """
        Mark an interrupted execution as cancelled.
        """

        finished_at = datetime.now(
            timezone.utc
        ).isoformat()

        async with self._lock:
            with self._get_connection() as conn:
                conn.execute(
                    """
                    UPDATE job_executions

                    SET
                        status = ?,
                        finished_at = ?,
                        error = ?

                    WHERE execution_id = ?
                    """,
                    (
                        "cancelled",
                        finished_at,
                        error,
                        execution_id,
                    ),
                )

    async def get_job_history(
        self,
        job_name: str,
        limit: int = 20,
    ) -> list[dict]:
        """
        Retrieve the most recent executions of a job.
        """

        async with self._lock:
            with self._get_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT *
                    FROM job_executions

                    WHERE job_name = ?

                    ORDER BY started_at DESC

                    LIMIT ?
                    """,
                    (
                        job_name,
                        limit,
                    ),
                ).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    async def get_recent_executions(
        self,
        limit: int = 50,
    ) -> list[dict]:
        """
        Retrieve recent executions across all jobs.
        """

        async with self._lock:
            with self._get_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT *
                    FROM job_executions

                    ORDER BY started_at DESC

                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    async def get_job_statistics(
        self,
        job_name: str,
    ) -> dict:
        """
        Retrieve aggregate execution statistics for a job.
        """

        async with self._lock:
            with self._get_connection() as conn:
                row = conn.execute(
                    """
                    SELECT
                        COUNT(*) AS total_executions,
                        SUM(
                            CASE WHEN status = 'success'
                            THEN 1 ELSE 0 END
                        ) AS successful_executions,

                        SUM(
                            CASE WHEN status = 'failed'
                            THEN 1 ELSE 0 END
                        ) AS failed_executions,

                        AVG(duration_seconds) AS average_duration,

                        MAX(started_at) AS last_execution

                    FROM job_executions

                    WHERE job_name = ?
                    """,
                    (job_name,),
                ).fetchone()

        return dict(row)
