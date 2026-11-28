"""
whatif.py: the What-if planner. Test a decision BEFORE making it.

Each "lever" changes the list of expected money movements (forecast events); the balance line is
then recomputed day by day. Nothing is estimated by the AI: same direct-method forecast, new inputs.

Levers
  customer_delay      {customer: days}     a customer pays N days later than expected
  customer_lost       [customer, ...]      a customer stops paying (nothing more from them)
  collect_at_risk     date or None         the abnormal late payer (e.g. Coral Bay) pays its overdue invoices on a date
  sales_change_pct    -50..+50             future (not yet invoiced) sales up or down; milk, packaging and
                                           ingredients bought for them move by the same % (more halloumi
                                           needs more milk, paid weekly, long before customers pay)
  new_monthly_cost    (amount, start)      e.g. 2 seasonal staff: EUR 3,200 every month on salary day (28th)
  one_off             (amount, date)       a one-off purchase (+) or extra receipt (-) on a date
  supplier_delay      {supplier: days}     negotiate to pay a supplier N days later

Run it:
    python src/whatif.py
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from forecast import ForecastResult

SALARY_DAY = 28

PRESETS = {
    "Metro Fresh pays 30 days later": {"customer_delay": {"Metro Fresh Markets": 30}},
    "Alpha Supermarkets stops paying": {"customer_lost": ["Alpha Supermarkets"]},
    "Coral Bay pays its overdue on 10 June": {"collect_at_risk": "2026-06-10"},
    "Hire 2 seasonal staff from July (€3,200/month)": {"new_monthly_cost": (3200, "2026-07-01")},
    "Summer sales +20%": {"sales_change_pct": 20},
    "Buy a new cheese vat on 15 June (€12,000)": {"one_off": (12000, "2026-06-15")},
    "Pay Kokkinos Farm 14 days later": {"supplier_delay": {"Kokkinos Farm": 14}},
}


@dataclass
class WhatIf:
    events: pd.DataFrame
    daily: pd.DataFrame
    summary: dict
    changes: list          # plain-language list of what was changed, with EUR effect


def _eur(x: float, sign: bool = False) -> str:
    s = f"€{abs(x):,.0f}"
    return ("+" if x >= 0 else "−") + s if sign else ("−" + s if x < 0 else s)


def _summary(daily: pd.DataFrame, start_balance: float) -> dict:
    low = daily.loc[daily.balance.idxmin()]
    neg = daily[daily.balance < 0]
    return {"start_balance": round(start_balance, 2), "lowest_balance": round(float(low.balance), 2),
            "lowest_date": low.date.date(), "first_negative_date": neg.date.min().date() if len(neg) else None,
            "days_negative": int(len(neg)), "end_balance": round(float(daily.balance.iloc[-1]), 2)}


def _daily(events: pd.DataFrame, days: pd.DatetimeIndex, start_balance: float) -> pd.DataFrame:
    ev = events[events.date.isin(days)]
    inflow = ev[ev.amount > 0].groupby("date").amount.sum().reindex(days, fill_value=0)
    outflow = ev[ev.amount < 0].groupby("date").amount.sum().reindex(days, fill_value=0)
    d = pd.DataFrame({"date": days, "inflow": inflow.values, "outflow": outflow.values})
    d["net"] = d.inflow + d.outflow
    d["balance"] = start_balance + d.net.cumsum()
    return d


def apply_whatif(res: ForecastResult, levers: dict) -> WhatIf:
    ev = res.events.copy()
    days = pd.DatetimeIndex(res.daily.date)
    start, end = days.min(), days.max()
    start_balance = res.summary["start_balance"]
    changes = []

    for cust, n in (levers.get("customer_delay") or {}).items():
        mask = (ev.party == cust) & (ev.amount > 0)
        moved_out = ev.loc[mask & (ev.date + pd.Timedelta(days=n) > end), "amount"].sum()
        ev.loc[mask, "date"] = ev.loc[mask, "date"] + pd.Timedelta(days=n)
        changes.append(f"{cust} pays {n} days later: €{moved_out:,.0f} moves beyond the 60-day window")

    for cust in levers.get("customer_lost") or []:
        mask = (ev.party == cust) & (ev.amount > 0)
        changes.append(f"{cust} stops paying: {_eur(-ev.loc[mask, 'amount'].sum())} in the next 60 days")
        ev = ev[~mask]

    if levers.get("collect_at_risk") and len(res.at_risk):
        day = pd.Timestamp(levers["collect_at_risk"])
        overdue = res.at_risk[res.at_risk.days_overdue > 0]
        amount = float(overdue.amount.sum())
        who = ", ".join(overdue.customer.unique())
        ev = pd.concat([ev, pd.DataFrame([{"date": day, "amount": amount, "source": "what-if",
                                           "category": "collection", "party": who,
                                           "detail": "overdue invoices collected"}])])
        changes.append(f"{who} pays its overdue €{amount:,.0f} on {day:%d %b}")

    pct = levers.get("sales_change_pct") or 0
    if pct:
        mask = ev.source == "projected sales"
        delta = ev.loc[mask, "amount"].sum() * pct / 100
        ev.loc[mask, "amount"] = ev.loc[mask, "amount"] * (1 + pct / 100)
        inputs = (ev.source == "projected purchases") & ev.category.isin(["milk", "packaging", "ingredients"])
        extra = ev.loc[inputs, "amount"].sum() * pct / 100
        ev.loc[inputs, "amount"] = ev.loc[inputs, "amount"] * (1 + pct / 100)
        changes.append(f"Future sales {pct:+d}%: {_eur(delta, sign=True)} cash in from customers in the window, "
                       f"{_eur(extra, sign=True)} for the extra milk, packaging and ingredients")

    if levers.get("new_monthly_cost"):
        amount, first = levers["new_monthly_cost"]
        first = pd.Timestamp(first)
        pay_days = [d for d in days if d.day == SALARY_DAY and d >= first]
        rows = [{"date": d, "amount": -float(amount), "source": "what-if", "category": "payroll",
                 "party": "New monthly cost", "detail": "what-if"} for d in pay_days]
        if rows:
            ev = pd.concat([ev, pd.DataFrame(rows)])
        changes.append(f"New monthly cost €{amount:,.0f} from {first:%d %b} (paid on the {SALARY_DAY}th): "
                       f"{len(rows)} payment(s) in the window")

    if levers.get("one_off"):
        amount, day = levers["one_off"]
        day = pd.Timestamp(day)
        ev = pd.concat([ev, pd.DataFrame([{"date": day, "amount": -float(amount), "source": "what-if",
                                           "category": "one-off", "party": "One-off", "detail": "what-if"}])])
        changes.append(f"One-off payment €{amount:,.0f} on {day:%d %b}")

    for sup, n in (levers.get("supplier_delay") or {}).items():
        mask = (ev.party == sup) & (ev.amount < 0)
        ev.loc[mask, "date"] = ev.loc[mask, "date"] + pd.Timedelta(days=n)
        changes.append(f"Pay {sup} {n} days later")

    ev = ev.sort_values("date", kind="stable").reset_index(drop=True)
    daily = _daily(ev, days, start_balance)
    return WhatIf(events=ev, daily=daily, summary=_summary(daily, start_balance), changes=changes)


def verdict(before: dict, after: dict) -> str:
    """One plain sentence comparing the two forecasts."""
    b, a = before["first_negative_date"], after["first_negative_date"]
    low = after["lowest_balance"] - before["lowest_balance"]
    if a is None and b is not None:
        head = "Your balance would stay positive for the next 60 days."
    elif a is None:
        head = "Your balance stays positive for the next 60 days."
    elif b is None:
        head = f"Careful: your balance would go negative on {a:%d %B}."
    elif a < b:
        head = f"Careful: you would go negative earlier, on {a:%d %B} instead of {b:%d %B}."
    elif a > b:
        head = f"You would go negative later, on {a:%d %B} instead of {b:%d %B}."
    else:
        head = f"You would still go negative on {a:%d %B}."
    word = "better" if low >= 0 else "worse"
    return (f"{head} Lowest point {_eur(abs(low))} {word} "
            f"({_eur(after['lowest_balance'])} on {after['lowest_date']:%d %b}); "
            f"{after['days_negative']} days below zero instead of {before['days_negative']}.")


if __name__ == "__main__":
    from fraud import held_invoice_numbers, score_payments
    from forecast import build_forecast
    from loader import load_tables

    t = load_tables()
    res = build_forecast(t, held_invoice_nos=held_invoice_numbers(score_payments(t)))
    base = _summary(res.daily, res.summary["start_balance"])
    print(f"Today's forecast: lowest €{base['lowest_balance']:,.0f}, negative from {base['first_negative_date']}\n")
    for name, lev in PRESETS.items():
        w = apply_whatif(res, lev)
        print(f"{name}\n  {'; '.join(w.changes)}\n  -> {verdict(base, w.summary)}\n")
