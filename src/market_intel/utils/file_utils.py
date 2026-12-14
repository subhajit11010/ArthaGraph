import yaml
from pathlib import Path


def get_yaml_file(filename: str | Path, filetype: str = "configs"):
    if filetype == "configs":
        file_path = Path(__file__).parents[3] / f"configs/{filename}"

    if not file_path.exists():
        raise FileNotFoundError(f"file not found: {file_path}")
    
    with file_path.open("r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    return data


if __name__ == "__main__":
    print(get_yaml_file("relationship_types.yaml"))
