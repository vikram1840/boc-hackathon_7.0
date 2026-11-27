"""
forecast.py: Module M1, the cash-flow forecast.

Idea in one sentence:
    future balance = today's balance + money expected IN - money expected OUT, day by day.

We build a list of future "cash events" from 5 sources, each explainable:
    IN  1. Open sales invoices       -> paid on (due date + that customer's usual delay)
    IN  2. Future sales (run-rate)   -> each customer keeps invoicing at its usual rhythm
    OUT 3. Open purchase invoices    -> paid on their due date (held payments excluded)
    OUT 4. Future purchases          -> each supplier keeps invoicing at its usual rhythm
    OUT 5. Recurring obligations     -> salaries, rent, loan, VAT, insurance...

Overdue invoices that are far later than the customer's normal behaviour are treated as
"at risk": they are NOT counted in the base forecast, but reported separately.

Run it:
    python src/forecast.py
It prints a summary and writes an interactive chart to outputs/forecast.html.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from loader import TODAY, current_balance, load_tables

HORIZON_DAYS = 60
AT_RISK_AFTER_DAYS = 14   # overdue by >14 days beyond the customer's usual delay -> "at risk"


@dataclass
class ForecastResult:
    daily: pd.DataFrame            # one row per day: inflow, outflow, net, balance
    events: pd.DataFrame           # every expected cash movement, with its reason
    at_risk: pd.DataFrame          # receipts we are NOT counting on
    summary: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------
def customer_payment_behaviour(sales: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """Each customer's usual delay (days after due date), from the last 12 months of PAID invoices."""
    paid = sales[(sales.status == "paid") & (sales.paid_date >= today - pd.Timedelta(days=365))].copy()
    paid["delay"] = (paid.paid_date - paid.due_date).dt.days
    return paid.groupby("customer_id")["delay"].agg(usual_delay="median", delay_sd="std").fillna(0)


def rhythm(df: pd.DataFrame, key: str) -> pd.DataFrame:
    """For each customer/supplier: how often they invoice, typical amount, terms, last invoice date."""
    rows = []
    for k, g in df.sort_values("issue_date").groupby(key):
        if len(g) < 3:                       # too little history to project
            continue
        rows.append({
            key: k,
            "every_days": g.issue_date.diff().dt.days.median(),
            "typical_amount": g.amount.tail(4).median(),   # median resists one-off spikes
            "terms_days": (g.due_date - g.issue_date).dt.days.median(),
            "last_issue": g.issue_date.max(),
        })
    return pd.DataFrame(rows)


def expand_obligations(obligations: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> list[dict]:
    events = []
    for o in obligations.itertuples():
        months = [int(m) for m in o.months.split(",")] if o.months else list(range(1, 13))
        for month_start in pd.date_range(start.replace(day=1), end, freq="MS"):
            if month_start.month not in months:
                continue
            d = month_start.replace(day=min(int(o.day_of_month), month_start.days_in_month))
            if start <= d <= end:
                events.append({"date": d, "amount": -float(o.amount), "source": "obligation",
                               "category": o.category, "party": o.counterparty, "detail": o.name})
    return events


# ---------------------------------------------------------------------------
# The forecast
# ---------------------------------------------------------------------------
def build_forecast(tables: dict, today: pd.Timestamp = TODAY, horizon: int = HORIZON_DAYS,
                   held_invoice_nos: set | None = None) -> ForecastResult:
    held_invoice_nos = held_invoice_nos or set()
    end = today + pd.Timedelta(days=horizon - 1)
    sales, purchases = tables["sales_invoices"], tables["purchase_invoices"]
    cust_names = tables["customers"].set_index("customer_id")["name"]
    supp = tables["suppliers"].set_index("supplier_id")
    events, at_risk = [], []

    # 1. Open sales invoices
    behaviour = customer_payment_behaviour(sales, today)
    open_sales = sales[sales.status == "open"].copy()
    open_sales["usual"] = open_sales.customer_id.map(behaviour["usual_delay"]).fillna(0)
    open_sales["expected"] = open_sales.due_date + pd.to_timedelta(open_sales.usual.round(), unit="D")
    # A customer is "at risk" if ANY of its invoices is far later than its normal behaviour.
    # Then we don't count on any of its open invoices (it has effectively stopped paying).
    late_beyond_normal = (today - open_sales.expected).dt.days > AT_RISK_AFTER_DAYS
    at_risk_ids = set(open_sales.loc[late_beyond_normal, "customer_id"])
    for inv in open_sales.itertuples():
        usual = inv.usual
        expected = inv.expected
        if inv.customer_id in at_risk_ids:
            at_risk.append({"invoice_id": inv.invoice_id, "customer": cust_names[inv.customer_id],
                            "amount": inv.amount, "due_date": inv.due_date,
                            "days_overdue": (today - inv.due_date).days, "usual_delay": usual})
            continue
        expected = max(expected, today)
        events.append({"date": expected, "amount": inv.amount, "source": "open sales invoice",
                       "category": "customer receipts", "party": cust_names[inv.customer_id],
                       "detail": inv.invoice_id})

    # 2. Future sales at each customer's usual rhythm
    at_risk_customers = {r["customer"] for r in at_risk}
    for r in rhythm(sales, "customer_id").itertuples():
        name = cust_names[r.customer_id]
        if name in at_risk_customers:          # don't assume new sales get paid by a customer who stopped paying
            continue
        usual = behaviour["usual_delay"].get(r.customer_id, 0)
        issue = r.last_issue + pd.Timedelta(days=r.every_days)
        while issue <= end:
            pay = issue + pd.Timedelta(days=r.terms_days + round(usual))
            if today <= pay <= end:
                events.append({"date": pay, "amount": r.typical_amount, "source": "projected sales",
                               "category": "customer receipts", "party": name,
                               "detail": f"projected invoice {issue.date()}"})
            issue += pd.Timedelta(days=r.every_days)

    # 3. Open purchase invoices (minus payments the fraud check is holding)
    for inv in purchases[purchases.status == "open"].itertuples():
        if inv.supplier_invoice_no in held_invoice_nos:
            continue
        events.append({"date": max(inv.due_date, today), "amount": -inv.amount,
                       "source": "open purchase invoice", "category": supp.loc[inv.supplier_id, "category"],
                       "party": supp.loc[inv.supplier_id, "name"], "detail": inv.supplier_invoice_no})

    # 4. Future purchases at each supplier's usual rhythm (ignore held/suspicious invoices)
    normal_purchases = purchases[~purchases.supplier_invoice_no.isin(held_invoice_nos)]
    for r in rhythm(normal_purchases, "supplier_id").itertuples():
        issue = r.last_issue + pd.Timedelta(days=r.every_days)
        while issue <= end:
            pay = issue + pd.Timedelta(days=r.terms_days)
            if today <= pay <= end:
                events.append({"date": pay, "amount": -r.typical_amount, "source": "projected purchases",
                               "category": supp.loc[r.supplier_id, "category"],
                               "party": supp.loc[r.supplier_id, "name"],
                               "detail": f"projected invoice {issue.date()}"})
            issue += pd.Timedelta(days=r.every_days)

    # 5. Recurring obligations
    events += expand_obligations(tables["recurring_obligations"], today, end)

    # --- Daily balance -----------------------------------------------------
    ev = pd.DataFrame(events)
    ev["date"] = pd.to_datetime(ev["date"]).dt.normalize()
    days = pd.date_range(today, end, freq="D")
    inflow = ev[ev.amount > 0].groupby("date").amount.sum().reindex(days, fill_value=0)
    outflow = ev[ev.amount < 0].groupby("date").amount.sum().reindex(days, fill_value=0)
    start_balance = current_balance(tables)
    daily = pd.DataFrame({"inflow": inflow, "outflow": outflow})
    daily["net"] = daily.inflow + daily.outflow
    daily["balance"] = start_balance + daily.net.cumsum()
    daily.index.name = "date"

    at_risk_df = pd.DataFrame(at_risk)
    result = ForecastResult(daily=daily.reset_index(), events=ev.sort_values("date").reset_index(drop=True),
                            at_risk=at_risk_df)
    result.summary = summarise(result, start_balance, today)
    return result


def summarise(res: ForecastResult, start_balance: float, today: pd.Timestamp) -> dict:
    d = res.daily
    low = d.loc[d.balance.idxmin()]
    negative = d[d.balance < 0]
    first_neg = negative.date.min() if len(negative) else None

    # What explains the gap? Look at the window from today to the first negative day.
    cutoff = first_neg if first_neg is not None else low.date
    window = res.events[res.events.date <= cutoff]
    out_by_cat = (-window[window.amount < 0].groupby("category").amount.sum()).sort_values(ascending=False)
    later_receipts = res.events[(res.events.date > cutoff) & (res.events.source == "open sales invoice")]

    drivers = [f"Payments due before {cutoff:%d %b}: "
               + ", ".join(f"{c} EUR {v:,.0f}" for c, v in out_by_cat.head(4).items())]
    if len(res.at_risk):
        top = res.at_risk.groupby("customer").amount.sum().sort_values(ascending=False)
        drivers.append("Not counted (abnormally overdue): "
                       + ", ".join(f"{c} EUR {v:,.0f}" for c, v in top.items()))
    if len(later_receipts):
        top = later_receipts.groupby("party").amount.sum().sort_values(ascending=False).head(3)
        drivers.append(f"Already invoiced but only expected after {cutoff:%d %b}: "
                       + ", ".join(f"{c} EUR {v:,.0f}" for c, v in top.items()))

    return {
        "today": today.date(),
        "start_balance": round(start_balance, 2),
        "lowest_balance": round(float(low.balance), 2),
        "lowest_date": low.date.date(),
        "first_negative_date": first_neg.date() if first_neg is not None else None,
        "days_negative": int((d.balance < 0).sum()),
        "end_balance": round(float(d.balance.iloc[-1]), 2),
        "at_risk_total": round(float(res.at_risk.amount.sum()), 2) if len(res.at_risk) else 0.0,
        "drivers": drivers,
    }


def balance_on(res: ForecastResult, date) -> float:
    """Forecast balance at the end of a given day (used later by the AI copilot)."""
    row = res.daily[res.daily.date == pd.Timestamp(date)]
    if row.empty:
        raise ValueError(f"{date} is outside the forecast horizon")
    return round(float(row.balance.iloc[0]), 2)


# ---------------------------------------------------------------------------
# Chart (soft blue/grey palette)
# ---------------------------------------------------------------------------
def save_chart(res: ForecastResult, path):
    import plotly.graph_objects as go

    d = res.daily
    fig = go.Figure()
    fig.add_bar(x=d.date, y=d.inflow, name="Money in", marker_color="#A9C4DE")
    fig.add_bar(x=d.date, y=d.outflow, name="Money out", marker_color="#C9CED6")
    fig.add_scatter(x=d.date, y=d.balance, name="Balance", mode="lines",
                    line=dict(color="#3F6E9A", width=3))
    fig.add_hline(y=0, line_color="#B0B7C3", line_dash="dot")
    s = res.summary
    if s["first_negative_date"]:
        fig.add_annotation(x=pd.Timestamp(s["first_negative_date"]), y=0, text=f"Negative from {s['first_negative_date']:%d %b}",
                           showarrow=True, arrowcolor="#7A8594", font=dict(color="#4A5563"))
    fig.update_layout(title="Kyriakou Dairy: 60-day cash forecast", barmode="relative",
                      plot_bgcolor="#F7F9FB", paper_bgcolor="white", yaxis_title="EUR",
                      font=dict(color="#4A5563"), legend=dict(orientation="h", y=-0.15))
    fig.write_html(path)


if __name__ == "__main__":
    from pathlib import Path

    tables = load_tables()
    # Payments the fraud check holds or sends for review are left out of the forecast
    try:
        from fraud import held_invoice_numbers, score_payments
        held = held_invoice_numbers(score_payments(tables))
        print(f"Fraud check: {len(held)} suspicious payments held -> not in the forecast")
    except ImportError:
        held = set()
        print("fraud.py not found: forecasting with ALL queued payments")
    res = build_forecast(tables, held_invoice_nos=held)

    s = res.summary
    print(f"Today {s['today']}  balance EUR {s['start_balance']:,.0f}")
    print(f"Lowest EUR {s['lowest_balance']:,.0f} on {s['lowest_date']}")
    print(f"First negative day: {s['first_negative_date']}  ({s['days_negative']} negative days in 60)")
    print(f"Balance in 60 days: EUR {s['end_balance']:,.0f}")
    print(f"At-risk receipts not counted: EUR {s['at_risk_total']:,.0f}")
    print("\nWhy:")
    for line in s["drivers"]:
        print(" -", line)

    out = Path(__file__).resolve().parent.parent / "outputs"
    out.mkdir(exist_ok=True)
    save_chart(res, out / "forecast.html")
    res.daily.to_csv(out / "forecast_daily.csv", index=False)
    print(f"\nChart: {out / 'forecast.html'}")
