"""
actions.py: Module M4, "Fix my cash gap" + Bank of Cyprus invoice financing.

Most tools stop at "you will be short on 28 June". This module answers "what do I do about it?"
It builds a concrete plan and shows the new balance line with the plan applied:

  Step 1  Chase the abnormal late payer (upside: NOT counted on, because they may not pay)
  Step 2  Invoice financing from Bank of Cyprus: get 80% of chosen open invoices NOW,
          from reliable (grade A) customers. The bank is repaid when the customer pays.
          Only invoices paid AFTER the lowest point help (earlier ones just move cash and cost fees),
          so we pick those, latest first, until the balance stays above a safety buffer.
  Step 3  If a gap remains: a temporary Bank of Cyprus overdraft limit sized to the exact shortfall
  Step 4  Keep suspicious supplier payments on hold until verified (already in the forecast)

Every number is computed here; the AI only explains it.

Run it:
    python src/actions.py
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from forecast import ForecastResult
from loader import TODAY
from receivables import late_payer_list, payer_scores

ADVANCE_RATE = 0.80          # bank advances 80% of the invoice value
FEE_PER_30_DAYS = 0.015      # old alternative-lender style price, kept for reference (not used)
ADVANCE_RATE_YEAR = 0.065    # interest on the advance, per year, for the days actually used (bank-style pricing)
SERVICE_FEE = 0.0025         # one-off service fee, 0.25% of the invoice value
# Benchmarks: new Cyprus loans to companies (up to EUR 1m) ~4.4% a year (CBC, Mar 2026); bank invoice discounting
# is typically priced 1.5-3% over base. Lower risk here: buyer-approved Jinius invoices, repaid into the BoC account.
FUNDING_DELAY_DAYS = 2       # money arrives 2 days after the request
SAFETY_BUFFER = 5_000        # keep at least this much in the account
MIN_LEAD_DAYS = 10           # only finance invoices expected at least 10 days from now


@dataclass
class GapPlan:
    steps: list                         # plain-language steps with amounts
    financed: pd.DataFrame              # invoices chosen for financing
    advance_total: float = 0.0
    fee_total: float = 0.0
    daily_before: pd.DataFrame = None
    daily_after: pd.DataFrame = None
    summary: dict = field(default_factory=dict)


def _daily_from_events(events: pd.DataFrame, start_balance: float, days: pd.DatetimeIndex) -> pd.DataFrame:
    flow = events.groupby("date").amount.sum().reindex(days, fill_value=0)
    out = pd.DataFrame({"date": days, "net": flow.values})
    out["balance"] = start_balance + out.net.cumsum()
    return out


def financing_candidates(res: ForecastResult, tables: dict, today: pd.Timestamp = TODAY) -> pd.DataFrame:
    """Open sales invoices from grade-A customers, expected far enough in the future to be worth financing."""
    grades = payer_scores(tables, today).set_index("name")["grade"]
    ev = res.events[res.events.source == "open sales invoice"].copy()
    ev["grade"] = ev.party.map(grades)
    ev = ev[(ev.grade == "A") & (ev.date >= today + pd.Timedelta(days=MIN_LEAD_DAYS))]
    return ev.rename(columns={"party": "customer", "detail": "invoice_id", "date": "expected_payment",
                              "amount": "invoice_amount"})[["invoice_id", "customer", "invoice_amount",
                                                            "expected_payment", "grade"]]


def build_gap_plan(res: ForecastResult, tables: dict, today: pd.Timestamp = TODAY,
                   buffer: float = SAFETY_BUFFER) -> GapPlan:
    days = pd.DatetimeIndex(res.daily.date)
    start_balance = res.summary["start_balance"]
    events = res.events[["date", "amount"]].copy()
    before = _daily_from_events(events, start_balance, days)

    # Pick invoices: those paid LAST first (so the bank is repaid after the low point), bigger first
    low_date = before.loc[before.balance.idxmin(), "date"]
    cands = financing_candidates(res, tables, today)
    cands = cands[cands.expected_payment > low_date].sort_values(
        ["expected_payment", "invoice_amount"], ascending=[False, False])
    chosen, extra = [], []
    after = before
    funding_day = today + pd.Timedelta(days=FUNDING_DELAY_DAYS)
    for c in cands.itertuples():
        if after.balance.min() >= buffer:
            break
        advance = round(c.invoice_amount * ADVANCE_RATE, 2)
        n_days = max(1, (c.expected_payment - funding_day).days)
        fee = round(advance * ADVANCE_RATE_YEAR * n_days / 365 + c.invoice_amount * SERVICE_FEE, 2)
        extra += [{"date": funding_day, "amount": advance},                       # bank pays us now
                  {"date": c.expected_payment, "amount": -(advance + fee)}]       # repaid when customer pays
        chosen.append({"invoice_id": c.invoice_id, "customer": c.customer, "invoice_amount": c.invoice_amount,
                       "expected_payment": c.expected_payment.date(), "advance": advance, "fee": fee})
        ev = pd.concat([events, pd.DataFrame(extra)], ignore_index=True)
        ev = ev[ev.date.isin(days)]                                               # repayments after 60 days drop out
        after = _daily_from_events(ev, start_balance, days)

    financed = pd.DataFrame(chosen)
    adv = float(financed.advance.sum()) if len(financed) else 0.0
    fee = float(financed.fee.sum()) if len(financed) else 0.0

    # Plain-language steps
    steps = []
    late = late_payer_list(tables, today)
    for r in late[late.abnormal].itertuples():
        steps.append({"step": f"Chase {r.name} today",
                      "amount": round(float(r.overdue_amount), 2),
                      "detail": f"€{r.overdue_amount:,.0f} overdue, {r.max_days_overdue} days (they usually pay "
                                f"{r.usual_delay:.0f} days late). Not counted in the plan: treat it as upside."})
    if len(financed):
        steps.append({"step": f"Finance {len(financed)} invoices with Bank of Cyprus",
                      "amount": round(adv, 2),
                      "detail": f"Receive €{adv:,.0f} on {funding_day:%d %b} against invoices from "
                                f"{', '.join(sorted(financed.customer.unique()))} (grade A payers). "
                                f"Estimated fee €{fee:,.0f}. The bank is repaid when they pay."})
    short = after[after.balance < buffer]
    overdraft = 0.0
    if len(short):
        overdraft = float(-(-(buffer - after.balance.min()) // 1000) * 1000)    # round up to €1,000
        steps.append({"step": f"Ask Bank of Cyprus for a temporary overdraft of €{overdraft:,.0f}",
                      "amount": overdraft,
                      "detail": f"Covers the remaining dip between {short.date.min():%d %b} and "
                                f"{short.date.max():%d %b} (keeps €{buffer:,.0f} safety buffer)."})
    steps.append({"step": "Keep suspicious supplier payments on hold",
                  "amount": None, "detail": "Pay only after calling the supplier on a phone number already on file."})

    low = after.loc[after.balance.idxmin()]
    summary = {
        "gap_before": round(float(before.balance.min()), 2),
        "first_negative_before": res.summary["first_negative_date"],
        "lowest_after": round(float(low.balance), 2),
        "lowest_after_date": low.date.date(),
        "days_negative_after": int((after.balance < 0).sum()),
        "advance_total": round(adv, 2),
        "fee_total": round(fee, 2),
        "invoices_financed": len(financed),
        "gap_closed": bool(after.balance.min() >= 0),
        "overdraft_needed": overdraft,
        "available_to_finance": round(float(financing_candidates(res, tables, today).invoice_amount.sum()
                                            * ADVANCE_RATE), 2),
    }
    return GapPlan(steps=steps, financed=financed, advance_total=adv, fee_total=fee,
                   daily_before=before, daily_after=after, summary=summary)


if __name__ == "__main__":
    from forecast import build_forecast
    from fraud import held_invoice_numbers, score_payments
    from loader import load_tables

    t = load_tables()
    res = build_forecast(t, held_invoice_nos=held_invoice_numbers(score_payments(t)))
    plan = build_gap_plan(res, t)
    s = plan.summary
    print(f"Before: lowest €{s['gap_before']:,.0f}, negative from {s['first_negative_before']}")
    print(f"After : lowest €{s['lowest_after']:,.0f} on {s['lowest_after_date']}, "
          f"{s['days_negative_after']} negative days, gap closed: {s['gap_closed']}")
    print(f"Financing: {s['invoices_financed']} invoices, advance €{s['advance_total']:,.0f}, "
          f"fee €{s['fee_total']:,.0f}; overdraft €{s['overdraft_needed']:,.0f}\n")
    for i, st in enumerate(plan.steps, 1):
        print(f"{i}. {st['step']}: {st['detail']}")
    print()
    print(plan.financed.to_string(index=False))
