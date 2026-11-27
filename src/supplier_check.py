"""
supplier_check.py: the supplier "known-facts" check (Vikram's idea).

Problem: invoice-redirection fraud. A fraudster hacks or spoofs a supplier's email and says
"our bank details have changed". Rules can flag it, but how do you CLEAR or CONFIRM it fast?

Idea: ask the supplier something only the real supplier knows, through a contact already on file
(phone / Jinius portal), NEVER by replying to the email that asked for the change:
    1. the dates and amounts of the last two payments they received from us
    2. the last 4 digits of the bank account we used to pay them

The real supplier can look this up in seconds. A fraudster with a hacked mailbox usually can't.

Scoring (adds to the fraud score):
    correct answer        -20   (but an IBAN change still needs a phone call: never fully cleared)
    wrong answer          +40   -> HOLD + fraud alert
    no answer in 24 hours +20

Only for EXISTING suppliers (at least 3 past payments). A brand-new supplier has no shared history,
so for them: phone call + company register check.

Run it:
    python src/supplier_check.py
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from loader import TODAY

MIN_PAST_PAYMENTS = 3
DATE_TOLERANCE_DAYS = 2
AMOUNT_TOLERANCE = 1.00
POINTS = {"pass": -20, "fail": 40, "no_answer": 20}


@dataclass
class Challenge:
    payment_id: str
    supplier: str
    contact: str            # where we send it (on file), never the requesting email
    message: str            # what the supplier sees
    expected: dict          # the answers we check against (never shown to the supplier)


def _supplier_id(tables: dict, name: str) -> str:
    s = tables["suppliers"]
    return s.loc[s.name == name, "supplier_id"].iloc[0]


def eligible(tables: dict, scored_row) -> bool:
    """Existing supplier with enough history, and a payment that is not simply PAY."""
    if scored_row.decision == "PAY":
        return False
    sid = _supplier_id(tables, scored_row.supplier)
    paid = tables["purchase_invoices"]
    return int(((paid.supplier_id == sid) & (paid.status == "paid")).sum()) >= MIN_PAST_PAYMENTS


def build_challenge(tables: dict, scored_row, today: pd.Timestamp = TODAY) -> Challenge:
    sid = _supplier_id(tables, scored_row.supplier)
    pi = tables["purchase_invoices"]
    paid = pi[(pi.supplier_id == sid) & (pi.status == "paid") & (pi.paid_date < today)]
    last2 = paid.sort_values("paid_date").tail(2)

    # The account WE paid them on before (from history, not from the new request)
    accounts = tables["supplier_bank_accounts"]
    old = accounts[(accounts.supplier_id == sid) & (accounts.valid_from <= today - pd.Timedelta(days=30))]
    old_iban = old.sort_values("valid_from").iloc[-1]["iban"] if len(old) else last2.iban.iloc[-1]

    created = tables["suppliers"].set_index("supplier_id").loc[sid, "created_date"]
    contact = f"Phone number on file since {pd.Timestamp(created):%Y} + Jinius supplier portal"
    message = (f"Kyriakou Dairy security check for {scored_row.supplier}. Before we pay invoice "
               f"{scored_row.supplier_invoice_no} (€{scored_row.amount:,.2f}), please confirm: "
               f"(1) the dates and amounts of the last two payments you received from us; "
               f"(2) the last 4 digits of the bank account we paid them into. "
               f"Reply here only, not by email.")
    expected = {"payments": [(r.paid_date.date(), round(float(r.amount), 2)) for r in last2.itertuples()],
                "last4": old_iban[-4:]}
    return Challenge(scored_row.payment_id, scored_row.supplier, contact, message, expected)


def verify(ch: Challenge, answers: list[tuple], last4: str | None) -> dict:
    """answers = [(date, amount), (date, amount)] in any order. Returns result + score change."""
    if not answers and not last4:
        return {"result": "no_answer", "points": POINTS["no_answer"],
                "explain": "No answer within 24 hours."}
    unmatched = list(ch.expected["payments"])
    hits = 0
    for d, a in answers:
        for exp in unmatched:
            if abs((pd.Timestamp(d) - pd.Timestamp(exp[0])).days) <= DATE_TOLERANCE_DAYS \
                    and abs(float(a) - exp[1]) <= AMOUNT_TOLERANCE:
                hits += 1
                unmatched.remove(exp)
                break
    iban_ok = (last4 or "").strip()[-4:] == ch.expected["last4"]
    ok = hits == len(ch.expected["payments"]) and iban_ok
    explain = (f"{hits} of {len(ch.expected['payments'])} payments matched; "
               f"account digits {'matched' if iban_ok else 'did NOT match'}.")
    return {"result": "pass" if ok else "fail", "points": POINTS["pass" if ok else "fail"], "explain": explain}


def apply(scored_row, outcome: dict) -> dict:
    """New score and decision after the check. An IBAN change is never fully cleared by the check."""
    score = max(0, min(100, int(scored_row.risk_score) + outcome["points"]))
    decision = "HOLD" if score >= 60 else "REVIEW" if score >= 30 else "PAY"
    if outcome["result"] == "fail":
        decision = "HOLD"
    if outcome["result"] == "pass" and "iban_changed_recently" in scored_row.signals and decision == "PAY":
        decision = "REVIEW"
    note = {"pass": "Supplier answered correctly.",
            "fail": "⚠️ Wrong answer: likely fraud. Payment blocked and fraud alert raised.",
            "no_answer": "No answer yet: keep on hold."}[outcome["result"]]
    if outcome["result"] == "pass" and "iban_changed_recently" in scored_row.signals:
        note += " Bank details changed, so still call them on the number on file before paying."
    return {"new_score": score, "new_decision": decision, "note": note}


def simulated_answer(ch: Challenge, genuine: bool) -> tuple[list, str]:
    """Demo helper: what a genuine supplier vs a fraudster would answer."""
    if genuine:
        return list(ch.expected["payments"]), ch.expected["last4"]
    # A fraudster guesses: round amounts, recent dates, digits of the NEW account
    return [(TODAY - pd.Timedelta(days=10), 6000.0), (TODAY - pd.Timedelta(days=40), 6000.0)], "4821"


if __name__ == "__main__":
    from fraud import score_payments
    from loader import load_tables

    t = load_tables()
    scored = score_payments(t)
    for row in scored.itertuples():
        if not eligible(t, row):
            continue
        ch = build_challenge(t, row)
        print(f"\n{row.payment_id} {row.supplier}  score {row.risk_score} {row.decision}")
        print("  send via:", ch.contact)
        for who, genuine in (("genuine supplier", True), ("fraudster", False)):
            out = verify(ch, *simulated_answer(ch, genuine))
            res = apply(row, out)
            print(f"  {who:<16} -> {out['result']:<5} {out['explain']}  => {res['new_score']} {res['new_decision']}")
