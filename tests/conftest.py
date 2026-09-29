import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import load_config  # noqa: E402

VIIRS_HEADER = ("latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,"
                "confidence,version,bright_ti5,frp,daynight,type")
MODIS_HEADER = ("latitude,longitude,brightness,scan,track,acq_date,acq_time,satellite,instrument,"
                "confidence,version,bright_t31,frp,daynight,type")


@pytest.fixture
def cfg():
    return load_config()


@pytest.fixture
def write_raw(tmp_path):
    """Write a raw FIRMS-style CSV named like the fetcher names it."""
    def _w(source: str, rows: list[str], start="20250101", days=5) -> Path:
        header = MODIS_HEADER if source.startswith("MODIS") else VIIRS_HEADER
        p = tmp_path / f"{source}_{start}_{days}d.csv"
        p.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
        return p
    return _w
