from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_config(path: Path | str | None = None) -> dict:
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    w, s, e, n = cfg["aoi"]["bbox"]
    if not (w < e and s < n and -180 <= w <= 180 and -90 <= s <= 90):
        raise ValueError(f"bbox must be [West, South, East, North], got {cfg['aoi']['bbox']}")
    return cfg


def resolve(cfg: dict, key: str) -> Path:
    """Project-relative path from the `paths` section."""
    return ROOT / cfg["paths"][key]
