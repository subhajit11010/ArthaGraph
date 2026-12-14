from dataclasses import dataclass


@dataclass
class IngestionJobConfig:
    """
    Configuration for an individual ingestion job.
    """

    name: str

    # Scheduling
    interval_seconds: float
    enabled: bool = True
    run_immediately: bool = True

    # Execution priority (higher number = higher priority)
    priority: int = 1

    # Retry configuration
    max_retries: int = 3
    retry_delay_seconds: float = 5.0

    # Execution timeout
    timeout_seconds: float | None = None

    def __post_init__(self):

        if not self.name or not self.name.strip():
            raise ValueError("Job name cannot be empty.")

        if self.interval_seconds <= 0:
            raise ValueError(
                f"Invalid interval for job '{self.name}'. "
                "interval_seconds must be greater than zero."
            )

        if self.max_retries < 0:
            raise ValueError(
                "max_retries cannot be negative."
            )

        if self.retry_delay_seconds < 0:
            raise ValueError(
                "retry_delay_seconds cannot be negative."
            )

        if self.timeout_seconds is not None and self.timeout_seconds <= 0:
            raise ValueError(
                "timeout_seconds must be greater than zero."
            )
