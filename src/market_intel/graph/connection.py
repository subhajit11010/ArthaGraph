import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from neo4j import AsyncGraphDatabase, AsyncDriver, AsyncSession

logger = logging.getLogger(__name__)


class Neo4jConnection:
    """
    Centralized asynchronous Neo4j connection manager. (Runs in my local system)
    Responsibilities:
        - Initialize the Neo4j async driver
        - Verify database connectivity
        - Provide reusable sessions
        - Close the driver safely
    """

    def __init__(
        self,
        uri: str,
        username: str,
        password: str,
        database: str = "neo4j",
        max_connection_pool_size: int = 20,
    ):
        self.uri = uri
        self.username = username
        self.password = password
        self.database = database
        self.max_connection_pool_size = max_connection_pool_size

        self._driver: AsyncDriver | None = None

    async def connect(self) -> None:
        """Initialize the Neo4j driver and verify connectivity."""

        if self._driver is not None:
            return

        self._driver = AsyncGraphDatabase.driver(
            self.uri,
            auth=(self.username, self.password),
            max_connection_pool_size=self.max_connection_pool_size,
        )

        try:
            await self._driver.verify_connectivity()
            logger.info("Connected to Neo4j successfully.")

        except Exception:
            await self._driver.close()
            self._driver = None
            logger.exception("Failed to connect to Neo4j.")
            raise

    async def close(self) -> None:
        """it close the Neo4j driver."""

        if self._driver is not None:
            await self._driver.close()
            self._driver = None
            logger.info("Neo4j connection closed.")

    @property
    def driver(self) -> AsyncDriver:
        """Return the initialized driver."""

        if self._driver is None:
            raise RuntimeError(
                "Neo4j driver is not initialized. Call connect() first."
            )

        return self._driver

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """
        it provides an asynchronous Neo4j session.
        Usage:
            async with connection.session() as session:
                ...
        """

        async with self.driver.session(
            database=self.database
        ) as session:
            yield session

    async def health_check(self) -> bool:
        """Check whether Neo4j is reachable."""
        try:
            await self.driver.verify_connectivity()
            return True

        except Exception:
            logger.exception("Neo4j health check failed.")
            return False
