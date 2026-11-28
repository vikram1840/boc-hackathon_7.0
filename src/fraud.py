"""
fraud.py: Module M3, payment protection.

Every payment waiting for approval gets a 0-100 risk score built from simple, explainable signals.
Same approach as score-based fraud flagging: many weak signals add up to a strong one.

Decision:   0-29 PAY    30-59 REVIEW (call the supplier)    60+ HOLD

All weights live in WEIGHTS below. Change them and re-run to see the effect.

17 rules in 7 groups: bank details (4), duplicates (2), amount (3), new supplier (2),
pressure (1), company register (3), patterns across suppliers and payments (2).

Company register: uses data/open_data/company_register.csv if you downloaded the real
data.gov.cy extract (mapped to: name, registration_no, status, registration_date), otherwise the
SAMPLE file next to it (fictional, for the demo). Only Cypriot (CY) suppliers are checked.

Run it:
    python src/fraud.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from loader import TODAY, load_tables

WEIGHTS = {
    "iban_not_on_file":       40,  # paying an IBAN we have never seen for this supplier
    "iban_changed_recently":  35,  # supplier's bank details changed in the last 30 days
    "iban_country_mismatch":  25,  # e.g. an Italian supplier suddenly using a Lithuanian account
    "change_by_email":        10,  # the bank-detail change arrived by email (classic BEC route)
    "duplicate_invoice_no":   60,  # same supplier invoice number already paid
    "duplicate_amount_30d":   40,  # same supplier, same amount, already paid in the last 30 days
    "amount_over_3x":         45,  # amount > 3x this supplier's usual invoice
    "amount_over_2x":         30,  # amount > 2x this supplier's usual invoice
    "new_supplier_7d":        25,  # supplier created in the last 7 days
    "first_payment":          10,  # never paid this supplier before
    "urgency":                10,  # marked urgent, or due within 2 days of the invoice date
    # --- added 22 Nov ---
    "round_amount":           10,  # exact round amount from a supplier who normally bills odd amounts
    "not_in_register":        25,  # Cypriot supplier not found in the company register
    "struck_off":             40,  # found, but struck off / dissolved / not active
    "registered_recently":    15,  # company registered less than 90 days ago
    "shared_iban":            30,  # this IBAN also belongs to ANOTHER supplier (ghost vendor)
    "velocity_new_iban":      20,  # 2+ payments to the same recently-added IBAN within 1 day
    "split_below_limit":      25,  # several invoices just under the approval limit in 7 days
    # --- added 28 Nov (independent sources, see trust.py) ---
    "vop_no_match":           40,  # the payee's bank says the account holder is someone else
}
REVIEW_FROM, HOLD_FROM = 30, 60
RECENT_CHANGE_DAYS = 30
APPROVAL_LIMIT = 5_000        # payments above this need a second approver (owner's setting)
REGISTER_RECENT_DAYS = 90

OPEN_DATA = Path(__file__).resolve().parent.parent / "data" / "open_data"


def load_register():
    """The company register (real extract if present, else the demo sample), or None."""
    for name in ("company_register.csv", "company_register_SAMPLE.csv"):
        f = OPEN_DATA / name
        if f.exists():
            reg = pd.read_csv(f, parse_dates=["registration_date"])
            reg["key"] = reg["name"].map(normalise_name)
            return reg
    return None


def normalise_name(name: str) -> str:
    """'Cool Logistics Ltd.' and 'COOL LOGISTICS LIMITED' -> 'COOL LOGISTICS'."""
    n = str(name).upper().replace(".", " ").replace(",", " ")
    for word in (" LIMITED", " LTD", " S A", " SA", " S R L", " SRL", " PLC"):
        n = n.replace(word, " ")
    return " ".join(n.split())


def is_round(x: float) -> bool:
    return round(float(x), 2) % 100 == 0


def _decision(score: int) -> str:
    return "HOLD" if score >= HOLD_FROM else "REVIEW" if score >= REVIEW_FROM else "PAY"


def score_payments(tables: dict, today: pd.Timestamp = TODAY) -> pd.DataFrame:
    queue = tables["pending_payments"]
    suppliers = tables["suppliers"].set_index("supplier_id")
    accounts = tables["supplier_bank_accounts"]
    purchases = tables["purchase_invoices"]
    paid = purchases[purchases.status == "paid"]
    register = load_register()
    queue_dates = queue.assign(requested_date=pd.to_datetime(queue.requested_date))

    rows = []
    for p in queue.itertuples():
        sup = suppliers.loc[p.supplier_id]
        hits = []   # (signal, explanation)

        # --- 1. Bank details -------------------------------------------------
        sup_acc = accounts[accounts.supplier_id == p.supplier_id].sort_values("valid_from")
        this_acc = sup_acc[sup_acc.iban == p.iban]
        if this_acc.empty:
            hits.append(("iban_not_on_file", "IBAN is not on file for this supplier"))
        else:
            acc = this_acc.iloc[-1]
            changed = len(sup_acc) > 1 and acc.valid_from > sup_acc.valid_from.min()
            days_since = (today - acc.valid_from).days
            if changed and days_since <= RECENT_CHANGE_DAYS:
                hits.append(("iban_changed_recently",
                             f"bank details changed {days_since} days ago"))
                if "email" in str(acc.change_source).lower():
                    hits.append(("change_by_email", "the change was requested by email"))
        iban_country = str(p.iban)[:2]
        if iban_country != sup.country:
            hits.append(("iban_country_mismatch",
                         f"{sup.country} supplier but the IBAN is from {iban_country}"))

        # --- 2. Duplicates ---------------------------------------------------
        sup_paid = paid[paid.supplier_id == p.supplier_id]
        if (sup_paid.supplier_invoice_no == p.supplier_invoice_no).any():
            when = sup_paid.loc[sup_paid.supplier_invoice_no == p.supplier_invoice_no, "paid_date"].iloc[0]
            hits.append(("duplicate_invoice_no",
                         f"invoice {p.supplier_invoice_no} was already paid on {when:%d %b %Y}"))
        elif ((sup_paid.amount.round(2) == round(p.amount, 2))
              & (sup_paid.paid_date >= today - pd.Timedelta(days=30))).any():
            hits.append(("duplicate_amount_30d", "same amount already paid to this supplier in the last 30 days"))

        # --- 3. Amount vs this supplier's normal -----------------------------
        history = sup_paid.sort_values("paid_date").tail(12)
        if len(history) >= 3:
            usual = history.amount.median()
            ratio = p.amount / usual
            if ratio > 3:
                hits.append(("amount_over_3x", f"amount is {ratio:.2f}x the usual EUR {usual:,.0f}"))
            elif ratio > 2:
                hits.append(("amount_over_2x", f"amount is {ratio:.2f}x the usual EUR {usual:,.0f}"))

        # --- 4. New supplier / first payment ---------------------------------
        if (today - sup.created_date).days <= 7:
            hits.append(("new_supplier_7d", f"supplier created {(today - sup.created_date).days} day(s) ago"))
        if sup_paid.empty:
            hits.append(("first_payment", "first ever payment to this supplier"))

        # --- 5. Urgency ------------------------------------------------------
        inv = purchases[(purchases.supplier_id == p.supplier_id)
                        & (purchases.supplier_invoice_no == p.supplier_invoice_no)]
        short_terms = len(inv) and (inv.due_date.iloc[0] - inv.issue_date.iloc[0]).days <= 2
        if "urgent" in str(p.request_channel).lower() or short_terms:
            hits.append(("urgency", "marked urgent / due within 2 days of the invoice date"))

        # --- 6. Round amount (only for suppliers with a history of odd amounts) -------
        if len(history) >= 3 and is_round(p.amount) and history.amount.map(is_round).mean() < 0.2:
            hits.append(("round_amount", f"exact round amount EUR {p.amount:,.0f}; this supplier normally bills odd amounts"))

        # --- 7. Company register (Cypriot suppliers only) ---------------------------
        if register is not None and sup.country == "CY":
            match = register[register.key == normalise_name(sup["name"])]
            if match.empty:
                hits.append(("not_in_register", "not found in the Cyprus company register"))
            else:
                m = match.iloc[0]
                if str(m.status).strip().lower() != "active":
                    hits.append(("struck_off", f"company register status: {m.status}"))
                elif (today - m.registration_date).days < REGISTER_RECENT_DAYS:
                    hits.append(("registered_recently",
                                 f"company registered only {(today - m.registration_date).days} days ago"))

        # --- 8. Patterns across suppliers and payments -----------------------------
        other = accounts[(accounts.iban == p.iban) & (accounts.supplier_id != p.supplier_id)]
        if len(other):
            names = ", ".join(suppliers.loc[other.supplier_id.unique(), "name"])
            hits.append(("shared_iban", f"this IBAN also belongs to: {names}"))
        if not this_acc.empty and (today - this_acc.iloc[-1].valid_from).days <= RECENT_CHANGE_DAYS:
            same_iban = queue_dates[(queue_dates.iban == p.iban)
                                    & ((queue_dates.requested_date - pd.Timestamp(p.requested_date)).abs()
                                       <= pd.Timedelta(days=1))]
            if len(same_iban) >= 2:
                hits.append(("velocity_new_iban", f"{len(same_iban)} payments to this new IBAN within a day"))
        near_limit = purchases[(purchases.supplier_id == p.supplier_id)
                               & (purchases.amount >= 0.9 * APPROVAL_LIMIT) & (purchases.amount < APPROVAL_LIMIT)
                               & ((purchases.issue_date - pd.Timestamp(p.requested_date)).abs() <= pd.Timedelta(days=7))]
        if 0.9 * APPROVAL_LIMIT <= p.amount < APPROVAL_LIMIT and len(near_limit) >= 2:
            hits.append(("split_below_limit",
                         f"{len(near_limit)} invoices just under the EUR {APPROVAL_LIMIT:,} approval limit within 7 days"))

        # --- 9. Independent sources: trust signals and Verification of Payee -----
        from trust import IDENTITY_SIGNALS, TRUST_POINTS, trust_for_payment
        trust, extra = trust_for_payment(sup["name"], p.iban, sup.country, tables, today)
        hits += extra
        risk = sum(WEIGHTS[s] for s, _ in hits)
        identity = sum(WEIGHTS[s] for s, _ in hits if s in IDENTITY_SIGNALS)
        offset = min(identity, sum(TRUST_POINTS[t] for t, _ in trust))   # trust offsets identity risk only
        score = max(0, min(100, risk - offset))
        n_paid = len(sup_paid)
        rows.append({
            "payment_id": p.payment_id, "supplier": sup["name"], "supplier_invoice_no": p.supplier_invoice_no,
            "amount": p.amount, "iban": p.iban, "channel": p.request_channel,
            "risk_score": score, "decision": _decision(score),
            "signals": [s for s, _ in hits],
            "reasons": [f"{why} (+{WEIGHTS[s]})" for s, why in hits],
            "trust": [why for _, why in trust],
            "trust_offset": offset,
            "trust_status": (f"Trusted supplier: {n_paid} verified payments" if n_paid >= 3
                             else "New supplier" if n_paid == 0 else f"{n_paid} past payments"),
        })

    return pd.DataFrame(rows).sort_values("risk_score", ascending=False).reset_index(drop=True)


def held_invoice_numbers(scored: pd.DataFrame) -> set:
    """Invoices NOT to pay yet (HOLD or REVIEW); the forecast leaves these out."""
    return set(scored.loc[scored.decision != "PAY", "supplier_invoice_no"])


if __name__ == "__main__":
    t = load_tables()
    s = score_payments(t)
    for r in s.itertuples():
        print(f"\n{r.payment_id}  {r.supplier:<32} EUR {r.amount:>10,.2f}   score {r.risk_score:>3}  -> {r.decision}")
        for reason in r.reasons:
            print(f"      - {reason}")
    at_stake = s.loc[s.decision != "PAY", "amount"].sum()
    print(f"\nPayments held or under review: EUR {at_stake:,.2f}")
