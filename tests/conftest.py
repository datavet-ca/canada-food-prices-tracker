"""Shared fixtures: a small StatCan-shaped table, no network."""
import sys
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from clean import STAPLES  # noqa: E402

RAW_COLS = ["REF_DATE", "GEO", "Products", "VALUE", "UOM", "SCALAR_FACTOR", "STATUS", "VECTOR"]


def month_range(start: str, end: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def raw_row(ref_date: str, geo: str, product: str, value, *, uom="Dollars", scalar="units",
            status="", vector="v1"):
    return {
        "REF_DATE": ref_date,
        "GEO": geo,
        "Products": product,
        "VALUE": "" if value is None else str(value),
        "UOM": uom,
        "SCALAR_FACTOR": scalar,
        "STATUS": status,
        "VECTOR": vector,
    }


def complete_staples_frame(
    geos: list[str],
    start: str = "2020-01",
    end: str = "2022-12",
    price: float = 10.0,
    extra_rows: list | None = None,
) -> pd.DataFrame:
    """All 20 staples, one price per month, for each geography (no gaps)."""
    months = month_range(start, end)
    rows = []
    for geo in geos:
        for product in STAPLES:
            for i, m in enumerate(months):
                rows.append(raw_row(m, geo, product, price, vector=f"{geo}:{product}"))
    if extra_rows:
        rows.extend(extra_rows)
    out = pd.DataFrame(rows, columns=RAW_COLS)
    # tidy() is used after load_raw(), which makes VALUE numeric.
    out["VALUE"] = pd.to_numeric(out["VALUE"], errors="coerce")
    out["Products"] = out["Products"].str.strip()
    return out


@pytest.fixture
def staples() -> dict:
    return STAPLES
