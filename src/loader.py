"""
loader.py: the ONE place where data enters the copilot.

Every engine (forecast, late payers, fraud) asks load_tables() for the same 8 tables.
They never care whether the rows came from the mock CSVs or from Bank of Cyprus / Jinius.

    source="demo"  -> data/*.csv (Kyriakou Dairy mock data)
    source="boc"   -> bank_transactions from the BoC sandbox, the rest from demo (adapter: later tonight)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TODAY = pd.Timestamp("2026-06-01")          # demo "today"

# Which columns are dates in each table (so pandas reads them as real dates)
DATE_COLUMNS = {
    "customers": [],
    "suppliers": ["created_date"],
    "supplier_bank_accounts": ["valid_from"],
    "sales_invoices": ["issue_date", "due_date", "paid_date"],
    "purchase_invoices": ["issue_date", "due_date", "paid_date"],
    "recurring_obligations": [],
    "bank_transactions": ["date"],
    "pending_payments": ["requested_date"],
}


def load_tables(source: str = "demo", data_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    """Return all 8 tables as a dict of DataFrames."""
    folder = data_dir or DATA_DIR
    tables = {}
    for name, date_cols in DATE_COLUMNS.items():
        df = pd.read_csv(folder / f"{name}.csv")
        for col in date_cols:
            df[col] = pd.to_datetime(df[col], errors="coerce")
        tables[name] = df

    # "months" is empty for monthly items: keep it as text ("" or "2,5,8,11"), never NaN
    ro = tables["recurring_obligations"]
    ro["months"] = ro["months"].fillna("").astype(str).str.replace(".0", "", regex=False)

    if source == "boc":
        from adapters.boc import load_bank_transactions   # written once the sandbox works
        tables["bank_transactions"] = load_bank_transactions()
    return tables


def current_balance(tables: dict[str, pd.DataFrame]) -> float:
    """Latest bank balance = balance after the last transaction (stable sort keeps same-day order)."""
    bt = tables["bank_transactions"].sort_values("date", kind="stable")
    return float(bt["balance_after"].iloc[-1])


if __name__ == "__main__":
    t = load_tables()
    for name, df in t.items():
        print(f"{name:<24} {len(df):>6} rows")
    print(f"\nBalance today: EUR {current_balance(t):,.0f}")
