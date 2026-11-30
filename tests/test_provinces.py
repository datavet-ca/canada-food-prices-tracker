"""Completeness / coverage rule (src/provinces.py)."""
import pandas as pd

from clean import STAPLES
from provinces import completeness_coverage, months_present, provinces_tidy

from conftest import complete_staples_frame, month_range, raw_row


def _staples_sub(df: pd.DataFrame) -> pd.DataFrame:
    """Mimic main(): numeric VALUE, staples only (after load_raw)."""
    out = df[df["Products"].isin(STAPLES)].copy()
    out["VALUE"] = pd.to_numeric(out["VALUE"], errors="coerce")
    return out


def test_months_present_counts_non_missing_only():
    rows = []
    for m in month_range("2021-01", "2021-12"):
        val = None if m == "2021-07" else 4.0
        rows.append(raw_row(m, "Canada", "Milk, 4 litres", val))
    sub = _staples_sub(pd.DataFrame(rows))
    counts = months_present(sub, "2021-01", "2021-12")
    assert counts.loc[("Canada", "Milk, 4 litres")] == 11


def test_coverage_keeps_complete_geos_and_excludes_missing_item():
    # Latest month 2022-12, so the latest-12 window is 2022-01..2022-12.
    raw = complete_staples_frame(
        ["Canada", "Quebec", "Newfoundland and Labrador"],
        start="2021-01",
        end="2022-12",
    )
    # NL has no 4 L milk in any month (the real-table exclusion).
    raw = raw[~((raw["GEO"] == "Newfoundland and Labrador") & (raw["Products"] == "Milk, 4 litres"))]
    sub = _staples_sub(raw)
    cov, kept, window_start, latest = completeness_coverage(
        sub, ["Canada", "Quebec", "Newfoundland and Labrador"]
    )
    assert latest == "2022-12"
    assert window_start == "2022-01"
    assert kept == ["Canada", "Quebec"]
    nl = cov.set_index("geo").loc["Newfoundland and Labrador"]
    assert not bool(nl["kept"])
    assert nl["items_full_2021"] == 19
    assert "Milk, 4 litres" in nl["reason_excluded"]


def test_coverage_excludes_geography_with_no_2021_base():
    # Territories in the real table start after 2021.
    canada = complete_staples_frame(["Canada"], start="2021-01", end="2022-12")
    late = complete_staples_frame(["Whitehorse, Yukon"], start="2022-01", end="2022-12")
    sub = _staples_sub(pd.concat([canada, late], ignore_index=True))
    cov, kept, _, _ = completeness_coverage(sub, ["Canada", "Whitehorse, Yukon"])
    assert kept == ["Canada"]
    row = cov.set_index("geo").loc["Whitehorse, Yukon"]
    assert not bool(row["kept"])
    assert row["items_full_2021"] == 0
    assert "no 2021 data" in row["reason_excluded"]
    assert "2022-01" in row["reason_excluded"]


def test_coverage_requires_all_twelve_recent_months():
    raw = complete_staples_frame(["Canada", "Alberta"], start="2021-01", end="2022-12")
    # Alberta missing the last month of milk — not a comparable basket.
    drop = (
        (raw["GEO"] == "Alberta")
        & (raw["Products"] == "Milk, 4 litres")
        & (raw["REF_DATE"] == "2022-12")
    )
    raw = raw[~drop]
    sub = _staples_sub(raw)
    cov, kept, _, _ = completeness_coverage(sub, ["Canada", "Alberta"])
    assert kept == ["Canada"]
    assert "Milk, 4 litres" in cov.set_index("geo").loc["Alberta", "reason_excluded"]


def test_provinces_tidy_starts_in_2021_and_maps_items():
    raw = complete_staples_frame(["Canada"], start="2020-01", end="2022-12")
    sub = _staples_sub(raw)
    out = provinces_tidy(sub, ["Canada"])
    assert out["ref_date"].min() == "2021-01-01"
    assert out["ref_date"].max() == "2022-12-01"
    assert set(out["item"]) == {label for label, _cat in STAPLES.values()}
    assert out["price_cad"].notna().all()
