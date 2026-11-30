"""Name cleaning and product × geography integrity (src/clean.py)."""
import pandas as pd
import pytest

from clean import STAPLES, load_raw, tidy

from conftest import RAW_COLS, complete_staples_frame, month_range, raw_row


def test_load_raw_strips_trailing_spaces_on_product_names(tmp_path):
    padded = "Roasted or ground coffee, 340 grams "
    assert padded.strip() in STAPLES
    path = tmp_path / "18100245.csv"
    df = pd.DataFrame(
        [raw_row("2021-01", "Canada", padded, "5.48", vector="v-coffee")],
        columns=RAW_COLS,
    )
    df.to_csv(path, index=False, encoding="utf-8-sig")
    out = load_raw(path)
    assert out.loc[0, "Products"] == "Roasted or ground coffee, 340 grams"
    assert out.loc[0, "VALUE"] == 5.48


def test_load_raw_coerces_suppressed_value_to_na(tmp_path):
    path = tmp_path / "raw.csv"
    pd.DataFrame(
        [raw_row("2021-01", "Canada", "Eggs, 1 dozen", "..", status="..")],
        columns=RAW_COLS,
    ).to_csv(path, index=False, encoding="utf-8-sig")
    out = load_raw(path)
    assert pd.isna(out.loc[0, "VALUE"])


def test_tidy_keeps_all_staples_and_maps_labels():
    raw = complete_staples_frame(["Canada", "Quebec", "Alberta"])
    out = tidy(raw)
    assert set(out["product"]) == set(STAPLES)
    assert set(out["geo"]) == {"Canada", "Quebec", "Alberta"}
    # short labels and categories come from STAPLES
    for product, (item, category) in STAPLES.items():
        rows = out[out["product"] == product]
        assert (rows["item"] == item).all()
        assert (rows["category"] == category).all()
    n_months = out["ref_date"].nunique()
    assert n_months == len(month_range("2020-01", "2022-12"))
    assert (out.groupby(["geo", "product"]).size() == n_months).all()
    assert not out.duplicated(["ref_date", "geo", "product"]).any()
    # REF_DATE YYYY-MM becomes YYYY-MM-01
    assert out["ref_date"].iloc[0] == "2020-01-01"
    assert (out["price_cad"] == 10.0).all()


def test_tidy_drops_geographies_outside_the_analysis_set():
    raw = complete_staples_frame(["Canada", "Manitoba"])
    out = tidy(raw)
    assert set(out["geo"]) == {"Canada"}


def test_tidy_rejects_a_renamed_or_missing_staple():
    raw = complete_staples_frame(["Canada"])
    raw = raw[raw["Products"] != "Milk, 4 litres"]
    with pytest.raises(AssertionError, match="Products not found"):
        tidy(raw)


def test_tidy_rejects_non_dollar_units():
    raw = complete_staples_frame(["Canada"])
    raw.loc[raw["Products"] == "Eggs, 1 dozen", "UOM"] = "Cents"
    with pytest.raises(AssertionError, match="Unexpected unit"):
        tidy(raw)


def test_tidy_rejects_gaps_in_a_series():
    raw = complete_staples_frame(["Canada"])
    drop = (raw["Products"] == "Eggs, 1 dozen") & (raw["REF_DATE"] == "2021-06")
    raw = raw[~drop]
    with pytest.raises(AssertionError, match="gaps"):
        tidy(raw)


def test_tidy_rejects_duplicate_month_geo_product():
    raw = complete_staples_frame(["Canada"])
    dup = raw.iloc[[0]].copy()
    raw = pd.concat([raw, dup], ignore_index=True)
    with pytest.raises(AssertionError):
        tidy(raw)
