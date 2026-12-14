import yaml
from src.market_intel.graph.relationships.relationship_registry import RelationshipRegistry


registry = RelationshipRegistry("relationship_types.yaml")
print(registry)
print("Total relationships:", len(registry))
reported = registry.get("reported")

print(reported.direction)



registry.validate_event_participant(
    relationship_type="reported",
    entity_type="company",
)


# 3. Validate an event approved by a regulator.
registry.validate_event_participant(
    relationship_type="approved_by",
    entity_type="regulatory_body",
)


# 4. Validate an entity-to-entity relationship.
registry.validate_entity_relationship(
    relationship_type="acquired",
    source_entity_type="company",
    target_entity_type="company",
)

registry.get_fallback(explicitly_stated=True)