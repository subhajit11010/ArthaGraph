class EntityConstraints:
    """
    Creates and manages Neo4j constraints for Entity nodes.
    """

    CONSTRAINTS = [
        """
        CREATE CONSTRAINT entity_uid_unique IF NOT EXISTS
        FOR (e:Entity)
        REQUIRE e.entity_uid IS UNIQUE
        """
    ]

    @classmethod
    async def create_constraints(cls, driver) -> None:
        """
        this will create all entity constraints.
        args:
            driver: Async Neo4j driver instance.
        """
        async with driver.session() as session:
            for query in cls.CONSTRAINTS:
                await session.run(query)

    @classmethod
    async def drop_constraints(cls, driver) -> None:
        """
        it will drop entity constraints.
        I have to use only when intentionally resetting the graph schema.
        """
        async with driver.session() as session:
            await session.run(
                """
                DROP CONSTRAINT entity_uid_unique IF EXISTS
                """
            )
