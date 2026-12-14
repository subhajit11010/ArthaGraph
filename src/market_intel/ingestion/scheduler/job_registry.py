from dataclasses import dataclass
from typing import Awaitable, Callable

from .job_config import IngestionJobConfig


# Type of an asynchronous ingestion function.
JobFunction = Callable[[], Awaitable[object]]


@dataclass
class RegisteredJob:
    """
    Represents a registered ingestion job.
    """

    config: IngestionJobConfig
    function: JobFunction


class JobRegistry:
    """
    Stores and manages all registered ingestion jobs.
    """

    def __init__(self):

        self._jobs: dict[str, RegisteredJob] = {}

    def register(
        self,
        config: IngestionJobConfig,
        function: JobFunction,
    ) -> None:
        """
        Register a new ingestion job.
        """

        if config.name in self._jobs:
            raise ValueError(
                f"Job '{config.name}' is already registered."
            )

        if not callable(function):
            raise TypeError(
                f"Function for job '{config.name}' must be callable."
            )

        self._jobs[config.name] = RegisteredJob(
            config=config,
            function=function,
        )

    def unregister(self, name: str) -> bool:
        """
        Remove a registered job.

        Returns True if the job existed and was removed.
        """

        if name not in self._jobs:
            return False

        del self._jobs[name]
        return True

    def get(self, name: str) -> RegisteredJob | None:
        """
        Retrieve a registered job by name.
        """

        return self._jobs.get(name)

    def get_all(self) -> list[RegisteredJob]:
        """
        Retrieve all registered jobs.
        """

        return list(self._jobs.values())

    def get_enabled(self) -> list[RegisteredJob]:
        """
        Retrieve only enabled jobs.
        """

        return [
            job
            for job in self._jobs.values()
            if job.config.enabled
        ]

    def enable(self, name: str) -> bool:
        """
        Enable a registered job.
        """

        job = self.get(name)

        if job is None:
            return False

        job.config.enabled = True
        return True

    def disable(self, name: str) -> bool:
        """
        Disable a registered job.
        """

        job = self.get(name)

        if job is None:
            return False

        job.config.enabled = False
        return True

    def exists(self, name: str) -> bool:
        """
        Check whether a job is registered.
        """

        return name in self._jobs

    def count(self) -> int:
        """
        Return the total number of registered jobs.
        """

        return len(self._jobs)
