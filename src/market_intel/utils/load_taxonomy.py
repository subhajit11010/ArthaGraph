from pathlib import Path
import yaml

def load_taxonomy(filename: str) -> str:
    TAXONOMY_DIR = Path(__file__).parent.parent.parent.parent / "configs"
    path = TAXONOMY_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True
    )

def load_taxonomy_as_dict(filename: str):
    """Loads the event taxonomy as dictionary from a YAML file."""
    TAXONOMY_DIR = Path(__file__).parent.parent.parent.parent / "configs"
    path = TAXONOMY_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_event_index(taxonomy: dict) -> dict:
    """Builds an O(1) fast-lookup index mapping each event to its similar events (siblings)."""
    index = {}
    event_types = taxonomy.get("event_types", {})
    
    for category, events in event_types.items():
        if not events:
            continue
        for event in events:
            # All other events in the same category are considered similar
            siblings = [e for e in events if e != event]
            index[event] = {
                "category": category,
                "similar_events": siblings
            }
    return index

def get_similar_events(event_index: dict, event_type: str) -> list:
    return event_index.get(event_type, {}).get("similar_events", [])