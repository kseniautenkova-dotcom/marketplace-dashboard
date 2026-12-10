"""Собирает компактные агрегаты для дашборда из соседнего проекта marketplace-analytics."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(__file__).resolve().parents[2] / "marketplace-analytics"
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)

products = pd.read_csv(SRC / "data/products.csv", usecols=["sku", "category"])
orders = pd.read_csv(SRC / "data/orders.csv", usecols=["date", "sku", "marketplace", "qty", "price", "discount", "status"])
orders = orders.merge(products, on="sku")
orders["month"] = orders["date"].str[:7]
orders["amount"] = orders["qty"] * orders["price"] * (1 - orders["discount"])
orders["gmv"] = orders["amount"].where(orders["status"] != "cancelled", 0)
orders["is_sold"] = (orders["status"] == "sold").astype(int)
orders["is_returned"] = (orders["status"] == "returned").astype(int)

om = (orders.groupby(["month", "marketplace", "category"])
      .agg(orders=("status", "size"), gmv=("gmv", "sum"),
           sold_orders=("is_sold", "sum"), returned_orders=("is_returned", "sum"))
      .reset_index())

mmc = pd.read_csv(SRC / "data/monthly_mp_category.csv")
monthly = mmc.merge(om, on=["month", "marketplace", "category"], how="outer").fillna(0)
monthly.round(2).to_csv(OUT / "monthly.csv", index=False)

pd.read_csv(SRC / "results/abc_xyz.csv").to_csv(OUT / "abc_xyz.csv", index=False)
pd.read_csv(SRC / "data/cohort_retention.csv").to_csv(OUT / "cohort_retention.csv", index=False)
pd.read_csv(SRC / "data/ad_spend.csv").to_csv(OUT / "ad_spend.csv", index=False)
print("Готово:", sorted(p.name for p in OUT.glob("*.csv")))
