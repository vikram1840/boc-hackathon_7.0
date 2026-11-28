"""
fraud_log.py: one log of every risk alert, with what was done about it.

Two kinds of rows:
  - Supplier payment alerts (fraud check: REVIEW / HOLD) and the action taken
  - Customer alerts (a customer starts paying abnormally late) and the action taken

Today's rows come from the live fraud score, late-payer engine and supplier checks.
Older rows come from data/fraud_log_history.csv (demo history, fictional, already resolved),
so the owner sees the track record: what was caught and how it ended.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from loader import TODAY
from receivables import late_payer_list

HISTORY_FILE = Path(__file__).resolve().parent.parent / "data" / "fraud_log_history.csv"

# Demo history: earlier alerts for the same fictional business, all resolved.
HISTORY = [
    ("2026-01-14", "Supplier payment", "Cool Logistics Ltd", "CL-2026-0112", 9450.00, 30, "REVIEW",
     "Amount 2.1x usual", "Verified by phone (fuel surcharge). Paid.", "Resolved"),
    ("2026-02-03", "Supplier payment", "Hellas Pack S.A.", "HP-2026-0301", 6080.40, 60, "HOLD",
     "Duplicate invoice number", "Duplicate rejected. Supplier issued a credit note.", "Resolved"),
    ("2026-03-11", "Supplier payment", "Agros Ingredient Ltd", "AI-0099", 4980.00, 75, "HOLD",
     "Look-alike supplier name; not in company register; first payment",
     "Blocked. Reported to Bank of Cyprus fraud team.", "Resolved"),
    ("2026-04-22", "Supplier payment", "Kokkinos Farm", "KF-2026-0712", 3410.15, 45, "REVIEW",
     "Bank details changed 3 days before payment",
     "Known-facts check passed + call on number on file (genuine bank switch). Paid.", "Resolved"),
    ("2026-04-24", "Customer", "Taverna Psarou", "KD-2026-00650", 2310.00, None, "WATCH",
     "Paid 52 days late (usually 40)", "Friendly reminder sent. Paid 3 days later.", "Resolved"),
    ("2026-05-08", "Supplier payment", "Macchine Casearie Rossi S.r.l.", "MCR-2026-0101", 6200.00, 30, "REVIEW",
     "Exact round amount; supplier normally bills odd amounts", "Checked against quote. Paid.", "Resolved"),
]
COLUMNS = ["logged_on", "type", "party", "reference", "amount", "risk_score", "decision", "reason",
           "action_taken", "status"]


def history() -> pd.DataFrame:
    if HISTORY_FILE.exists():
        df = pd.read_csv(HISTORY_FILE)
    else:
        df = pd.DataFrame(HISTORY, columns=COLUMNS)
    df["logged_on"] = pd.to_datetime(df["logged_on"])
    return df


def _action(row, eligible: bool, check) -> str:
    if check:
        outcome, res = check
        word = {"pass": "passed", "fail": "FAILED", "no_answer": "no reply"}[outcome["result"]]
        return f"Known-facts check {word} → {res['new_decision']}. {res['note']}"
    if row.decision == "HOLD":
        return ("Held. Known-facts check sent via contact on file." if eligible
                else "Held. Call supplier on a known number + company register check.")
    return "Sent to owner for review."


def build_log(tables: dict, scored: pd.DataFrame, checks: dict | None = None,
              today: pd.Timestamp = TODAY, confirmed: set | None = None) -> pd.DataFrame:
    """checks = {payment_id: (outcome, result)} from the supplier known-facts check.
    confirmed = payment_ids the owner marked as genuine (false alarm)."""
    import supplier_check as sc

    checks, confirmed = checks or {}, confirmed or set()
    rows = []
    for r in scored[scored.decision != "PAY"].itertuples():
        check = checks.get(r.payment_id)
        decision = check[1]["new_decision"] if check else r.decision
        score = check[1]["new_score"] if check else r.risk_score
        if r.payment_id in confirmed:
            decision = "PAY"
            check = None
        rows.append({
            "logged_on": pd.to_datetime(tables["pending_payments"].set_index("payment_id")
                                        .loc[r.payment_id, "requested_date"]),
            "type": "Supplier payment", "party": r.supplier, "reference": r.supplier_invoice_no,
            "amount": r.amount, "risk_score": score, "decision": decision,
            "reason": "; ".join(x.split(" (+")[0] for x in r.reasons[:3]),
            "action_taken": ("Owner confirmed genuine (false alarm) after checking. Paid; rule weight noted."
                             if r.payment_id in confirmed else _action(r, sc.eligible(tables, r), check)),
            "status": "Resolved" if decision == "PAY" else "Open"})

    for p in late_payer_list(tables, today).itertuples():
        if not p.abnormal:
            continue
        became_abnormal = today - pd.Timedelta(days=int(p.max_days_overdue - p.usual_delay - 14))
        rows.append({
            "logged_on": became_abnormal, "type": "Customer", "party": p.name, "reference": "open invoices",
            "amount": p.overdue_amount, "risk_score": None, "decision": "WATCH",
            "reason": f"{p.max_days_overdue} days overdue (usually {p.usual_delay:.0f}); stopped paying",
            "action_taken": f"Reminder: {p.reminder_tone}. Not counted in the cash forecast.",
            "status": "Open"})

    log = pd.concat([history(), pd.DataFrame(rows)], ignore_index=True)
    return log.sort_values("logged_on", ascending=False).reset_index(drop=True)
