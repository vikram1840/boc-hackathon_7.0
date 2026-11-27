"""
receivables.py: Module M2, late payers and payer reliability.

Key idea: "late" only matters when it's late FOR THAT CUSTOMER.
  - Taverna Psarou always pays ~40 days after the due date. 32 days overdue is normal for them.
  - Coral Bay Resort usually pays ~10 days late. 36 days overdue is a warning sign.

For every customer we compute:
  usual_delay      median days paid after the due date (last 12 months)
  delay_sd         how predictable they are (standard deviation of the delay)
  status           ok / late-but-normal / ABNORMAL
  reliability      0-100 score + grade A/B/C (A = good enough to finance their invoices)
  reminder_tone    none / friendly / firm / final

Run it:
    python src/receivables.py
"""

from __future__ import annotations

import pandas as pd

from loader import TODAY, load_tables

ABNORMAL_AFTER_DAYS = 14   # overdue by more than this BEYOND the customer's usual delay = abnormal
FINAL_NOTICE_DAYS = 60     # overdue by more than this = final notice

# Reliability score weights (tune these: every point is explainable)
W_LATENESS = 0.5     # points lost per day of usual delay (max 30)
W_VOLATILITY = 2.0   # points lost per day of standard deviation (max 25)
P_ABNORMAL = 40      # points lost if currently abnormally late
P_SHORT_HISTORY = 15 # points lost if fewer than 6 paid invoices


def payment_behaviour(sales: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    paid = sales[(sales.status == "paid") & (sales.paid_date >= today - pd.Timedelta(days=365))].copy()
    paid["delay"] = (paid.paid_date - paid.due_date).dt.days
    return paid.groupby("customer_id").agg(
        usual_delay=("delay", "median"),
        delay_sd=("delay", "std"),
        paid_invoices=("delay", "size"),
        paid_amount_12m=("amount", "sum"),
    ).fillna({"delay_sd": 0})


def open_invoices(tables: dict, today: pd.Timestamp = TODAY) -> pd.DataFrame:
    """Every unpaid invoice with how late it is vs. that customer's normal behaviour."""
    sales = tables["sales_invoices"]
    beh = payment_behaviour(sales, today)
    o = sales[sales.status == "open"].copy()
    o = o.merge(tables["customers"][["customer_id", "name", "segment"]], on="customer_id")
    o["usual_delay"] = o.customer_id.map(beh["usual_delay"]).fillna(0)
    o["days_overdue"] = (today - o.due_date).dt.days.clip(lower=0)
    o["expected_date"] = o.due_date + pd.to_timedelta(o.usual_delay.round(), unit="D")
    o["days_past_expected"] = (today - o.expected_date).dt.days
    o["status"] = "not due yet"
    o.loc[o.days_overdue > 0, "status"] = "late, normal for this customer"
    o.loc[o.days_past_expected > ABNORMAL_AFTER_DAYS, "status"] = "ABNORMAL"
    return o.sort_values(["status", "days_overdue"], ascending=[True, False])


def payer_scores(tables: dict, today: pd.Timestamp = TODAY) -> pd.DataFrame:
    """One row per customer: behaviour, current exposure, reliability score and reminder advice."""
    beh = payment_behaviour(tables["sales_invoices"], today)
    o = open_invoices(tables, today)
    cust = tables["customers"].set_index("customer_id")

    rows = []
    for cid, c in cust.iterrows():
        b = beh.loc[cid] if cid in beh.index else None
        inv = o[o.customer_id == cid]
        abnormal = (inv.status == "ABNORMAL").any()
        usual = float(b.usual_delay) if b is not None else 0.0
        sd = float(b.delay_sd) if b is not None else 0.0
        n_paid = int(b.paid_invoices) if b is not None else 0

        # --- reliability score: start at 100, subtract explainable penalties
        reasons = []
        score = 100.0
        p = min(30, usual * W_LATENESS)
        if p >= 1:
            score -= p; reasons.append(f"usually pays {usual:.0f} days after due date (-{p:.0f})")
        p = min(25, sd * W_VOLATILITY)
        if p >= 1:
            score -= p; reasons.append(f"payment timing varies by ±{sd:.0f} days (-{p:.0f})")
        if abnormal:
            score -= P_ABNORMAL; reasons.append(f"currently far later than usual (-{P_ABNORMAL})")
        if n_paid < 6:
            score -= P_SHORT_HISTORY; reasons.append(f"only {n_paid} paid invoices on record (-{P_SHORT_HISTORY})")
        score = max(0, round(score))
        grade = "A" if score >= 75 else "B" if score >= 50 else "C"

        overdue = inv[inv.days_overdue > 0]
        max_overdue = int(overdue.days_overdue.max()) if len(overdue) else 0
        if abnormal and max_overdue > FINAL_NOTICE_DAYS:
            tone = "final notice"
        elif abnormal:
            tone = "firm: call + email"
        elif max_overdue > usual:
            tone = "friendly"          # later than THEIR normal, but not alarming yet
        else:
            tone = "none"              # overdue, but within their normal pattern: no need to chase

        rows.append({
            "customer_id": cid, "name": c["name"], "segment": c["segment"],
            "usual_delay": round(usual), "delay_sd": round(sd, 1), "paid_invoices_12m": n_paid,
            "open_amount": round(inv.amount.sum(), 2), "overdue_amount": round(overdue.amount.sum(), 2),
            "max_days_overdue": max_overdue, "abnormal": abnormal,
            "reliability": score, "grade": grade, "reminder_tone": tone,
            "why": "; ".join(reasons) if reasons else "pays on time, consistently",
        })

    df = pd.DataFrame(rows)
    # Priority for follow-up: abnormal first, then by overdue amount
    return df.sort_values(["abnormal", "overdue_amount"], ascending=[False, False]).reset_index(drop=True)


def late_payer_list(tables: dict, today: pd.Timestamp = TODAY) -> pd.DataFrame:
    """Customers who need action today: later than their own normal pattern."""
    s = payer_scores(tables, today)
    return s[s.reminder_tone != "none"]


if __name__ == "__main__":
    t = load_tables()
    pd.set_option("display.width", 200)
    s = payer_scores(t)
    print("PAYER RELIABILITY (all customers)")
    print(s[["name", "usual_delay", "delay_sd", "open_amount", "overdue_amount",
             "max_days_overdue", "abnormal", "reliability", "grade"]].to_string(index=False))

    print("\nNEEDS ACTION TODAY")
    for r in late_payer_list(t).itertuples():
        flag = "ABNORMAL" if r.abnormal else "a little later than usual"
        print(f" - {r.name}: EUR {r.overdue_amount:,.0f} overdue, up to {r.max_days_overdue} days "
              f"(usually {r.usual_delay} days late) -> {flag}; reminder: {r.reminder_tone}")
