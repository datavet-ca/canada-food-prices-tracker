"""Equal-weight basket index (2021 average = 100) from sql/analysis.sql."""
import sqlite3
from pathlib import Path

import pandas as pd

from clean import STAPLES
from run_sql import split_named_blocks

ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / "sql" / "analysis.sql").read_text()
BLOCKS = dict(split_named_blocks(SQL))


def _run(prices: pd.DataFrame, query: str, prov: pd.DataFrame | None = None) -> pd.DataFrame:
    con = sqlite3.connect(":memory:")
    prices.to_sql("prices", con, index=False)
    if prov is None:
        prov = prices[["ref_date", "geo", "product", "item", "price_cad"]].copy()
    prov.to_sql("prov_prices", con, index=False)
    con.executescript(BLOCKS["setup_views"])
    out = pd.read_sql_query(BLOCKS[query] if query in BLOCKS else query, con)
    con.close()
    return out


def test_split_named_blocks_finds_setup_and_queries():
    names = [name for name, _ in split_named_blocks(SQL)]
    assert names[0] == "setup_views"
    assert "q05_basket_index_monthly" in names
    assert "q10_provinces_basket" in names


def test_basket_index_is_100_when_prices_equal_2021_average():
    rows = []
    for month in range(1, 13):
        rows.append({"ref_date": f"2021-{month:02d}-01", "geo": "Canada",
                     "product": "Eggs, 1 dozen", "item": "Eggs (12)",
                     "category": "Dairy & eggs", "price_cad": 4.0})
        rows.append({"ref_date": f"2021-{month:02d}-01", "geo": "Canada",
                     "product": "Milk, 4 litres", "item": "Milk (4 L)",
                     "category": "Dairy & eggs", "price_cad": 6.0})
    out = _run(pd.DataFrame(rows), "q05_basket_index_monthly")
    ca = out[out["geo"] == "Canada"]
    assert (ca["n_items"] == 2).all()
    assert (ca["basket_index_2021_100"] == 100).all()
    # 12-month average is only defined once the window is full
    assert pd.isna(ca.iloc[10]["index_12m_avg"])
    assert ca.iloc[11]["index_12m_avg"] == 100


def test_basket_index_is_mean_of_item_relatives():
    # 2021 averages: A=10, B=20. In Jan 2022, A rises 20% and B is unchanged
    # -> index = 100 * mean(1.2, 1.0) = 110.
    rows = []
    for month in range(1, 13):
        rows.append({"ref_date": f"2021-{month:02d}-01", "geo": "Canada",
                     "product": "A", "item": "A", "category": "X", "price_cad": 10.0})
        rows.append({"ref_date": f"2021-{month:02d}-01", "geo": "Canada",
                     "product": "B", "item": "B", "category": "X", "price_cad": 20.0})
    rows.append({"ref_date": "2022-01-01", "geo": "Canada",
                 "product": "A", "item": "A", "category": "X", "price_cad": 12.0})
    rows.append({"ref_date": "2022-01-01", "geo": "Canada",
                 "product": "B", "item": "B", "category": "X", "price_cad": 20.0})
    out = _run(pd.DataFrame(rows), "q05_basket_index_monthly")
    jan = out[(out["geo"] == "Canada") & (out["ref_date"] == "2022-01-01")].iloc[0]
    assert jan["basket_index_2021_100"] == 110
    assert jan["n_items"] == 2


def test_q10_provincial_basket_change_and_cost():
    """q10 requires all 20 staples. Canada: +50% change; Alberta: +25%; same cost."""
    # Canada 2021: all items 10; 2022: first 10 items stay 10, last 10 go to 20
    #   mean ratio = (10*1.0 + 10*2.0) / 20 = 1.5 -> +50%; cost = 15*20 = 300? 
    #   last-12 avg: 10 items at 10 + 10 items at 20 = 300, vs 2021 cost 200.
    # Alberta 2021: all 10; 2022: first 15 stay 10, last 5 go to 20
    #   mean ratio = (15*1.0 + 5*2.0)/20 = 1.25 -> +25%; cost = 15*10+5*20 = 250.
    products = list(STAPLES.keys())
    assert len(products) == 20
    rows = []
    for geo, n_doubled in (("Canada", 10), ("Alberta", 5)):
        for i, product in enumerate(products):
            item = STAPLES[product][0]
            p2022 = 20.0 if i >= 20 - n_doubled else 10.0
            for month in range(1, 13):
                rows.append({"ref_date": f"2021-{month:02d}-01", "geo": geo,
                             "product": product, "item": item, "price_cad": 10.0})
                rows.append({"ref_date": f"2022-{month:02d}-01", "geo": geo,
                             "product": product, "item": item, "price_cad": p2022})
    out = _run(pd.DataFrame(rows), "q10_provinces_basket")
    got = out.set_index("geo")
    assert got.loc["Canada", "change_vs_2021_pct"] == 50.0
    assert got.loc["Alberta", "change_vs_2021_pct"] == 25.0
    assert got.loc["Canada", "basket_cost_cad"] == 300.0
    assert got.loc["Alberta", "basket_cost_cad"] == 250.0
    # Alberta cost vs Canada: 250/300 - 1 = -16.666... rounded to 1 decimal -> -16.7
    assert got.loc["Alberta", "cost_vs_canada_pct"] == -16.7
    assert got.loc["Canada", "cost_vs_canada_pct"] == 0.0
    assert got.loc["Canada", "rank_change_low_to_high"] == 2
    assert got.loc["Alberta", "rank_change_low_to_high"] == 1
    assert got.loc["Canada", "from_month"] == "2022-01-01"
    assert got.loc["Canada", "to_month"] == "2022-12-01"
