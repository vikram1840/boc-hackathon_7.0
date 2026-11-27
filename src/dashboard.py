"""
dashboard.py: numbers for the Overview dashboard, for any range of months.

Past days use the real bank transactions; future days use the forecast.
So a range like "May to June" shows May as it happened and June as expected.
"""

from __future__ import annotations

import pandas as pd

from forecast import ForecastResult
from loader import TODAY
from receivables import payer_scores


def month_options(tables: dict, res: ForecastResult) -> list[pd.Period]:
    first = tables["bank_transactions"].date.min().to_period("M")
    last = res.daily.date.max().to_period("M")
    return list(pd.period_range(first, last, freq="M"))


def period_view(tables: dict, res: ForecastResult, scored: pd.DataFrame,
                start: pd.Period, end: pd.Period, today: pd.Timestamp = TODAY) -> dict:
    lo, hi = start.start_time, end.end_time.normalize()
    bt = tables["bank_transactions"].sort_values("date", kind="stable")
    past = bt[(bt.date >= lo) & (bt.date <= hi) & (bt.date < today)]
    ev = res.events
    future = ev[(ev.date >= max(lo, today)) & (ev.date <= hi)]

    # Balance line: actual end-of-day balance, then the forecast
    actual_bal = bt.groupby("date").balance_after.last().reset_index().rename(columns={"balance_after": "balance"})
    actual_bal["kind"] = "Actual"
    fc = res.daily[["date", "balance"]].assign(kind="Forecast")
    balance = pd.concat([actual_bal, fc])
    balance = balance[(balance.date >= lo) & (balance.date <= hi)]

    # Monthly money in / out
    a = past.assign(month=past.date.dt.to_period("M").astype(str), kind="Actual")
    f = future.assign(month=future.date.dt.to_period("M").astype(str), kind="Forecast")
    both = pd.concat([a[["month", "kind", "amount"]], f[["month", "kind", "amount"]]])
    monthly = both.assign(money_in=both.amount.clip(lower=0), money_out=both.amount.clip(upper=0)) \
        .groupby(["month", "kind"], as_index=False)[["money_in", "money_out"]].sum()

    week = ev[(ev.date >= today) & (ev.date < today + pd.Timedelta(days=7))]
    flagged = scored[scored.decision != "PAY"]
    money_in = float(past.amount.clip(lower=0).sum() + future.amount.clip(lower=0).sum())
    money_out = float(-(past.amount.clip(upper=0).sum() + future.amount.clip(upper=0).sum()))

    return {
        "kpi": {
            "money_in": money_in, "money_out": money_out, "net": money_in - money_out,
            "has_forecast": len(future) > 0, "has_actual": len(past) > 0,
            "on_hold_amount": float(flagged.amount.sum()), "on_hold_count": len(flagged),
            "overdue_from_customers": float(payer_scores(tables, today).overdue_amount.sum()),
            "due_next_7": float(-week[week.amount < 0].amount.sum()),
            "expected_next_7": float(week[week.amount > 0].amount.sum()),
        },
        "balance": balance,
        "monthly": monthly,
        "on_hold": flagged,
        "payments_due": future[future.amount < 0],
        "expected_in": future[future.amount > 0],
        "outgoing": past[past.amount < 0],
        "incoming": past[past.amount > 0],
    }
