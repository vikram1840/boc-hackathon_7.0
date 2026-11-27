"""
generate_data.py: mock data for the demo business "Kyriakou Dairy" (fictional halloumi producer, Limassol).

Creates 8 tables in data/ that look like what Bank of Cyprus (bank_transactions) and Jinius
(invoices, suppliers, payments) would give us. Demo "today" = 1 June 2026.

Planted cases the engine must find:
  Late payers : Coral Bay Resort stops paying (abnormal); Taverna Psarou always ~40 days late (normal)
  Fraud queue : PP001 IBAN changed to Lithuania by email + 3x amount; PP002 duplicate invoice;
                PP003 brand-new supplier, urgent; PP004 milk invoice ~3x usual
  Cash gap    : balance ~EUR 16,000 today, goes negative on 28 June (salary day)

Run from the project folder:   python src/generate_data.py
Same seed -> same data every time.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
SEED = 42
START = pd.Timestamp("2025-01-01")             # bank history starts here
INVOICE_START = pd.Timestamp("2024-10-01")     # invoices start earlier so Jan 2025 already has receipts
TODAY = pd.Timestamp("2026-06-01")          # the demo "today"
HISTORY_END = TODAY - pd.Timedelta(days=1)   # last day of bank history
OPENING_BALANCE = 110_000.0                  # bank balance on 1 Jan 2025 (EUR)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
rng = np.random.default_rng(SEED)

# Seasonality factors by month (1 = average month)
TOURISM_SEASON = {1: .45, 2: .45, 3: .6, 4: .85, 5: 1.0, 6: 1.25,
                  7: 1.45, 8: 1.5, 9: 1.25, 10: .9, 11: .55, 12: .6}
SUPERMARKET_SEASON = {1: .9, 2: .9, 3: .95, 4: 1.0, 5: 1.05, 6: 1.15,
                      7: 1.15, 8: 1.15, 9: 1.05, 10: .95, 11: .9, 12: 1.0}
# Sheep/goat milk is most plentiful in spring; the dairy also builds stock for summer
MILK_SEASON = {1: .8, 2: .9, 3: 1.1, 4: 1.3, 5: 1.45, 6: 1.4,
               7: 1.1, 8: .9, 9: .8, 10: .75, 11: .75, 12: .8}

COMPANY_IBAN = "CY17002001280000001200527600"   # the dairy's own BoC account (fake)


def fake_iban(country: str) -> str:
    """Return a fake but realistic-looking IBAN for a country code."""
    lengths = {"CY": 24, "GR": 23, "IT": 23, "DE": 18, "LT": 16}
    digits = "".join(str(d) for d in rng.integers(0, 10, lengths.get(country, 20)))
    return f"{country}{rng.integers(10, 99)}{digits}"


def money(x: float) -> float:
    return round(float(x), 2)


# ---------------------------------------------------------------------------
# 1. Customers
# ---------------------------------------------------------------------------
# typical_delay / delay_sd = how many days AFTER the due date they usually pay
customers = pd.DataFrame([
    # id,    name,                       segment,       country, terms, every_days, avg_amount, delay, sd
    ("C001", "Alpha Supermarkets",        "supermarket", "CY", 60, 7,  7500, 3,  3),
    ("C002", "Metro Fresh Markets",       "supermarket", "CY", 75, 7,  5500, 10, 3),
    ("C003", "Coral Bay Resort",          "hotel",       "CY", 30, 14, 2600, 10, 3),
    ("C004", "Amathus Beach Hotel",       "hotel",       "CY", 30, 14, 2400, 5,  3),
    ("C005", "Paphos Sunset Hotel",       "hotel",       "CY", 30, 14, 2100, 8,  4),
    ("C006", "Ayia Napa Blue Hotel",      "hotel",       "CY", 30, 14, 2300, 3,  2),
    ("C007", "Limassol Marina Suites",    "hotel",       "CY", 30, 14, 1800, 6,  3),
    ("C008", "Taverna Psarou",            "restaurant",  "CY", 30, 14, 650,  40, 6),
    ("C009", "Meze House Nicosia",        "restaurant",  "CY", 30, 14, 700,  5,  3),
    ("C010", "Old Port Grill",            "restaurant",  "CY", 30, 14, 600,  7,  4),
    ("C011", "Fig Tree Kitchen",          "restaurant",  "CY", 30, 14, 550,  4,  3),
    ("C012", "Larnaca Seafront Taverna",  "restaurant",  "CY", 30, 14, 680,  9,  4),
    ("C013", "Troodos Mountain Inn",      "restaurant",  "CY", 30, 14, 500,  6,  3),
    ("C014", "Kato Paphos Meze",          "restaurant",  "CY", 30, 14, 620,  5,  3),
    ("C015", "Protaras Beach Bar",        "restaurant",  "CY", 30, 14, 580,  8,  4),
    ("C016", "Mittelmeer Feinkost GmbH",  "export",      "DE", 45, 30, 18000, 0, 2),
], columns=["customer_id", "name", "segment", "country", "payment_terms_days",
            "invoice_every_days", "avg_invoice_amount", "typical_delay", "delay_sd"])

SEASON_BY_SEGMENT = {"supermarket": SUPERMARKET_SEASON, "hotel": TOURISM_SEASON,
                     "restaurant": TOURISM_SEASON, "export": {m: 1.0 for m in range(1, 13)}}

# ---------------------------------------------------------------------------
# 2. Sales invoices (what customers owe the dairy)
# ---------------------------------------------------------------------------
sales_rows = []
inv_no = 1
for c in customers.itertuples():
    season = SEASON_BY_SEGMENT[c.segment]
    first = INVOICE_START + pd.Timedelta(days=int(rng.integers(0, c.invoice_every_days)))
    for issue in pd.date_range(first, HISTORY_END, freq=f"{c.invoice_every_days}D"):
        factor = season[issue.month]
        amount = c.avg_invoice_amount * factor * rng.normal(1, 0.08)

        due = issue + pd.Timedelta(days=c.payment_terms_days)
        delay = max(-2, round(rng.normal(c.typical_delay, c.delay_sd)))   # days paid after due date

        # PLANTED CASE: Coral Bay Resort stops paying from April 2026 (abnormal)
        if c.customer_id == "C003" and issue >= pd.Timestamp("2026-03-25"):
            delay = 999

        paid = due + pd.Timedelta(days=delay)
        is_paid = paid < TODAY
        sales_rows.append({
            "invoice_id": f"KD-{issue.year}-{inv_no:05d}",
            "customer_id": c.customer_id,
            "issue_date": issue.date(),
            "due_date": due.date(),
            "amount": money(amount),
            "status": "paid" if is_paid else "open",
            "paid_date": paid.date() if is_paid else None,
        })
        inv_no += 1

sales_invoices = pd.DataFrame(sales_rows).sort_values("issue_date").reset_index(drop=True)

# ---------------------------------------------------------------------------
# 3. Suppliers and their bank accounts
# ---------------------------------------------------------------------------
suppliers = pd.DataFrame([
    # id,   name,                            category,      country, created,      terms, every, avg
    ("S001", "Kokkinos Farm",                "milk",        "CY", "2019-03-01", 7,  7,  2900),
    ("S002", "Ttooulis Goat Farm",           "milk",        "CY", "2020-06-15", 7,  7,  2400),
    ("S003", "Agios Ambrosios Sheep Co-op",  "milk",        "CY", "2018-01-10", 7,  7,  3300),
    ("S004", "Hellas Pack S.A.",             "packaging",   "GR", "2021-02-01", 30, 30, 6100),
    ("S005", "Agros Ingredients Ltd",        "ingredients", "CY", "2019-09-01", 30, 30, 2450),
    ("S006", "Cool Logistics Ltd",           "logistics",   "CY", "2022-04-01", 30, 30, 4500),
    ("S007", "Macchine Casearie Rossi S.r.l.", "machinery", "IT", "2020-11-20", 30, 91, 6200),
    ("S008", "Prime Dairy Equipment Ltd",    "machinery",   "CY", "2026-05-31", 0,  0,  0),   # PLANTED: brand-new supplier
], columns=["supplier_id", "name", "category", "country", "created_date",
            "payment_terms_days", "invoice_every_days", "avg_invoice_amount"])

bank_accounts = []
for s in suppliers.itertuples():
    bank_accounts.append({"supplier_id": s.supplier_id, "iban": fake_iban(s.country),
                          "valid_from": s.created_date, "change_source": "onboarding"})

# PLANTED CASE: the Italian machinery firm's IBAN "changes" to a Lithuanian account,
# two days before demo day, after an email request.
FRAUD_IBAN = fake_iban("LT")
bank_accounts.append({"supplier_id": "S007", "iban": FRAUD_IBAN,
                      "valid_from": "2026-05-30", "change_source": "email request"})
supplier_bank_accounts = pd.DataFrame(bank_accounts)


def iban_on(supplier_id: str, date: pd.Timestamp) -> str:
    """The supplier's IBAN that was valid on a given date."""
    rows = supplier_bank_accounts[(supplier_bank_accounts.supplier_id == supplier_id)
                                  & (pd.to_datetime(supplier_bank_accounts.valid_from) <= date)]
    return rows.sort_values("valid_from").iloc[-1]["iban"]


# ---------------------------------------------------------------------------
# 4. Purchase invoices (what the dairy owes suppliers)
# ---------------------------------------------------------------------------
purchase_rows = []
prefix = {"S001": "KF", "S002": "TG", "S003": "AAC", "S004": "HP",
          "S005": "AI", "S006": "CL", "S007": "MCR"}
counters = {k: 100 for k in prefix}

for s in suppliers.itertuples():
    if s.invoice_every_days == 0:
        continue
    first = INVOICE_START + pd.Timedelta(days=int(rng.integers(0, min(s.invoice_every_days, 20))))
    for issue in pd.date_range(first, HISTORY_END, freq=f"{s.invoice_every_days}D"):
        factor = MILK_SEASON[issue.month] if s.category == "milk" else 1.0
        amount = s.avg_invoice_amount * factor * rng.normal(1, 0.07)
        due = issue + pd.Timedelta(days=int(s.payment_terms_days))
        paid = due + pd.Timedelta(days=int(rng.integers(-1, 2)))   # the dairy pays on time
        counters[s.supplier_id] += 1
        purchase_rows.append({
            "invoice_id": f"PI-{len(purchase_rows) + 1:05d}",
            "supplier_id": s.supplier_id,
            "supplier_invoice_no": f"{prefix[s.supplier_id]}-{issue.year}-{counters[s.supplier_id]:04d}",
            "issue_date": issue.date(),
            "due_date": due.date(),
            "amount": money(amount),
            "iban": iban_on(s.supplier_id, issue),
            "status": "paid" if paid < TODAY else "open",
            "paid_date": paid.date() if paid < TODAY else None,
        })

purchase_invoices = pd.DataFrame(purchase_rows)

# PLANTED: make sure Hellas Pack invoice HP-2026-0388 exists and is already PAID (for the duplicate)
hp = purchase_invoices[(purchase_invoices.supplier_id == "S004")
                       & (purchase_invoices.status == "paid")].iloc[-1].name
purchase_invoices.loc[hp, "supplier_invoice_no"] = "HP-2026-0388"
HP_DUP_AMOUNT = purchase_invoices.loc[hp, "amount"]

# PLANTED: extra invoices that sit behind the suspicious pending payments
extra = [
    {"supplier_id": "S007", "supplier_invoice_no": "MCR-2026-0118", "issue_date": "2026-05-29",
     "due_date": "2026-06-05", "amount": 18500.00, "iban": FRAUD_IBAN},
    {"supplier_id": "S008", "supplier_invoice_no": "PDE-0001", "issue_date": "2026-05-31",
     "due_date": "2026-06-01", "amount": 7800.00, "iban": iban_on("S008", TODAY)},
    {"supplier_id": "S001", "supplier_invoice_no": "KF-2026-0999", "issue_date": "2026-05-30",
     "due_date": "2026-06-03", "amount": 9900.00, "iban": iban_on("S001", TODAY)},
]
for e in extra:
    e.update({"invoice_id": f"PI-{len(purchase_invoices) + 1:05d}", "status": "open", "paid_date": None})
    purchase_invoices = pd.concat([purchase_invoices, pd.DataFrame([e])], ignore_index=True)

purchase_invoices["issue_date"] = pd.to_datetime(purchase_invoices["issue_date"]).dt.date
purchase_invoices["due_date"] = pd.to_datetime(purchase_invoices["due_date"]).dt.date
purchase_invoices = purchase_invoices.sort_values("issue_date").reset_index(drop=True)

# ---------------------------------------------------------------------------
# 5. Recurring obligations (salaries, rent, loan, VAT, ...)
# ---------------------------------------------------------------------------
recurring_obligations = pd.DataFrame([
    # id,   name,                           category,      counterparty,                 amount, frequency,  day, months
    ("R01", "Salaries (14 staff)",          "payroll",     "Employees",                  28500, "monthly",   28, ""),
    ("R02", "Social insurance & GHS",       "payroll",     "Social Insurance Services",  5200,  "monthly",   10, ""),
    ("R03", "Rent: production unit",        "rent",        "Ypsonas Industrial Estates", 3500,  "monthly",   1,  ""),
    ("R04", "Bank of Cyprus loan repayment", "loan",       "Bank of Cyprus",             6200,  "monthly",   15, ""),
    ("R05", "Electricity",                  "utilities",   "EAC",                        5400,  "monthly",   20, ""),
    ("R06", "Water",                        "utilities",   "Water Board of Limassol",    600,   "monthly",   25, ""),
    ("R07", "VAT payment",                  "tax",         "Tax Department",             9500,  "quarterly", 10, "2,5,8,11"),
    ("R08", "Equipment & product insurance", "insurance",  "Atlantic Insurance",         8400,  "annual",    15, "6"),
    ("R09", "Bank fees",                    "bank",        "Bank of Cyprus",             45,    "monthly",   30, ""),
], columns=["obligation_id", "name", "category", "counterparty", "amount",
            "frequency", "day_of_month", "months"])


def obligation_dates(row, start, end):
    """All dates on which an obligation falls between start and end."""
    months = [int(m) for m in row.months.split(",")] if row.months else list(range(1, 13))
    dates = []
    for month_start in pd.date_range(start.replace(day=1), end, freq="MS"):
        if month_start.month not in months:
            continue
        day = min(row.day_of_month, month_start.days_in_month)
        d = month_start.replace(day=day)
        if start <= d <= end:
            dates.append(d)
    return dates


# ---------------------------------------------------------------------------
# 6. Bank transactions (what really went through the BoC account)
# ---------------------------------------------------------------------------
cust_names = customers.set_index("customer_id")["name"]
supp_names = suppliers.set_index("supplier_id")["name"]
txns = []

for r in sales_invoices[sales_invoices.status == "paid"].itertuples():
    txns.append({"date": pd.Timestamp(r.paid_date), "amount": r.amount,
                 "counterparty": cust_names[r.customer_id], "counterparty_iban": None,
                 "category": "customer_payment", "reference": r.invoice_id})

for r in purchase_invoices[purchase_invoices.status == "paid"].itertuples():
    txns.append({"date": pd.Timestamp(r.paid_date), "amount": -r.amount,
                 "counterparty": supp_names[r.supplier_id], "counterparty_iban": r.iban,
                 "category": f"supplier_payment", "reference": r.supplier_invoice_no})

for o in recurring_obligations.itertuples():
    for d in obligation_dates(o, START, HISTORY_END):
        amount = o.amount * (rng.normal(1, 0.05) if o.category in ("utilities", "tax") else 1)
        txns.append({"date": d, "amount": -money(amount), "counterparty": o.counterparty,
                     "counterparty_iban": None, "category": o.category, "reference": o.name})

bank_transactions = pd.DataFrame(txns)
bank_transactions = bank_transactions[(bank_transactions.date >= START) & (bank_transactions.date <= HISTORY_END)]
bank_transactions = bank_transactions.sort_values(["date", "amount"], ascending=[True, False]).reset_index(drop=True)
bank_transactions.insert(0, "txn_id", [f"T{i + 1:06d}" for i in range(len(bank_transactions))])
bank_transactions["balance_after"] = (OPENING_BALANCE + bank_transactions["amount"].cumsum()).round(2)
bank_transactions["date"] = bank_transactions["date"].dt.date
bank_transactions["account_iban"] = COMPANY_IBAN

# ---------------------------------------------------------------------------
# 7. Pending payments (the payment queue waiting for Andreas's approval today)
# ---------------------------------------------------------------------------
open_pi = purchase_invoices[purchase_invoices.status == "open"]


def queue_row(pid, inv, channel, requested="2026-06-01", amount=None, iban=None, invoice_no=None):
    return {"payment_id": pid, "supplier_id": inv["supplier_id"],
            "supplier_invoice_no": invoice_no or inv["supplier_invoice_no"],
            "amount": amount if amount is not None else inv["amount"],
            "iban": iban or inv["iban"], "requested_date": requested,
            "request_channel": channel}


queue = []
# Suspicious ones
queue.append(queue_row("PP001", open_pi[open_pi.supplier_invoice_no == "MCR-2026-0118"].iloc[0], "email", "2026-05-31"))
queue.append(queue_row("PP002", purchase_invoices.loc[purchase_invoices.supplier_invoice_no == "HP-2026-0388"].iloc[0],
                       "email (PDF attached)"))
queue.append(queue_row("PP003", open_pi[open_pi.supplier_invoice_no == "PDE-0001"].iloc[0], "phone + email, marked urgent", "2026-05-31"))
queue.append(queue_row("PP004", open_pi[open_pi.supplier_invoice_no == "KF-2026-0999"].iloc[0], "supplier portal"))
# Normal ones: the latest open invoice of some regular suppliers
for i, sid in enumerate(["S002", "S003", "S005", "S006"], start=5):
    candidates = open_pi[open_pi.supplier_id == sid]
    if len(candidates):
        queue.append(queue_row(f"PP{i:03d}", candidates.iloc[-1], "supplier portal"))
pending_payments = pd.DataFrame(queue)

# ---------------------------------------------------------------------------
# 8. Save everything
# ---------------------------------------------------------------------------
DATA_DIR.mkdir(parents=True, exist_ok=True)
tables = {
    "customers": customers.drop(columns=["invoice_every_days", "avg_invoice_amount", "typical_delay", "delay_sd"]),
    "suppliers": suppliers.drop(columns=["invoice_every_days", "avg_invoice_amount"]),
    "supplier_bank_accounts": supplier_bank_accounts,
    "sales_invoices": sales_invoices,
    "purchase_invoices": purchase_invoices,
    "recurring_obligations": recurring_obligations,
    "bank_transactions": bank_transactions,
    "pending_payments": pending_payments,
}
for name, df in tables.items():
    df.to_csv(DATA_DIR / f"{name}.csv", index=False)
    print(f"  {name:<24} {len(df):>6} rows")

print(f"\nDemo 'today': {TODAY.date()}   Bank balance on {HISTORY_END.date()}: "
      f"EUR {bank_transactions['balance_after'].iloc[-1]:,.2f}")
print(f"Files written to: {DATA_DIR}")
