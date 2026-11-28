"""
trust.py: independent sources that make a supplier MORE trustworthy (or expose a fake one).

Answer to the mentor question "suppliers change often, how can you confirm a new one?":
a new supplier is NOT suspicious by itself. We check it against sources the fraudster
does not control, and a genuine supplier passes automatically.

  Source                         Real service                                      In this demo
  ----------------------------   ------------------------------------------------  ----------------------
  Name <-> IBAN match (VoP)      EU Verification of Payee, mandatory for euro      simulated directory
                                 area banks since 9 Oct 2025, works across banks
  Company register               data.gov.cy (Registrar of Companies)              sample extract
  VAT number                     EU VIES service                                   simulated
  Jinius verified business       Jinius onboarding (documents + EUR 1 account      list of verified names
                                 validation)

Trust only OFFSETS identity risk (new supplier, first payment, recently registered).
It never cancels transaction risk (duplicate invoice, changed bank details, unusual amount).
"""

from __future__ import annotations

import re

import pandas as pd

from fraud import load_register, normalise_name

TRUST_POINTS = {"vop_match": 15, "register_active": 10, "jinius_verified": 20, "vat_valid": 5}
IDENTITY_SIGNALS = {"new_supplier_7d", "first_payment", "registered_recently"}

# Businesses verified on Jinius (our integration-environment test companies + long-standing partners)
JINIUS_VERIFIED = {"KOKKINOS FARM", "HELLAS PACK", "COOL LOGISTICS", "ROSSI DAIRY MACHINES"}

# Simulated answers of the payee's bank (Verification of Payee). Real accounts on file are matched to
# their supplier; these overrides are the demo's fraud and onboarding cases (all fictional).
VOP_OVERRIDES = {
    "LT181239682802508853": "UAB Nordline Trading",           # the 'new' Rossi account from the email
    "CY79262122109549248632001764": "Kyriakos Michael",       # Prime Dairy Equipment: a personal account
    "CY50005003190196765774221528": "Troodos Packaging Supplies Ltd",
    "LT617300010123456789": "SIA Baltic Goods",
}
VIES_DEMO = {                                                  # VAT number -> registered name
    "CY10456789K": "Troodos Packaging Supplies Ltd",
}


def vop_check(payee_name: str, iban: str, tables: dict | None = None) -> tuple[str, str | None]:
    """Returns ('match' | 'no_match' | 'not_available', account holder name)."""
    holder = VOP_OVERRIDES.get(iban)
    if holder is None and tables is not None:
        acc = tables["supplier_bank_accounts"]
        sup = tables["suppliers"].set_index("supplier_id")
        on_file = acc[acc.iban == iban]
        if len(on_file):
            holder = sup.loc[on_file.supplier_id.iloc[0], "name"]
    if holder is None:
        return "not_available", None
    a, b = normalise_name(payee_name), normalise_name(holder)
    return ("match" if a == b or a in b or b in a else "no_match"), holder


def register_check(name: str, today: pd.Timestamp) -> tuple[str, str]:
    reg = load_register()
    if reg is None:
        return "not_available", "register not loaded"
    m = reg[reg.key == normalise_name(name)]
    if m.empty:
        return "not_found", "not found in the company register"
    r = m.iloc[0]
    if str(r.status).strip().lower() != "active":
        return "struck_off", f"status: {r.status}"
    days = (today - r.registration_date).days
    if days < 90:
        return "recent", f"active, but registered only {days} days ago ({r.registration_no})"
    return "active", f"active since {r.registration_date:%Y} ({r.registration_no})"


def vat_check(vat: str, name: str) -> tuple[str, str]:
    vat = (vat or "").replace(" ", "").upper()
    if not vat:
        return "not_provided", "no VAT number given"
    if not re.fullmatch(r"CY\d{8}[A-Z]", vat):
        return "invalid", f"{vat} is not a valid Cyprus VAT format"
    holder = VIES_DEMO.get(vat)
    if holder and normalise_name(holder) == normalise_name(name):
        return "valid", f"{vat} valid, registered to {holder}"
    return "invalid", f"{vat} not registered to this name"


def jinius_verified(name: str) -> bool:
    return normalise_name(name) in JINIUS_VERIFIED


def trust_for_payment(supplier_name: str, iban: str, country: str, tables: dict,
                      today: pd.Timestamp) -> tuple[list, list]:
    """Trust signals and extra risk signals for a queued payment.
    Returns (trust [(signal, text)], risk [(signal, text)])."""
    trust, risk = [], []
    vop, holder = vop_check(supplier_name, iban, tables)
    if vop == "match":
        trust.append(("vop_match", "name matches the bank account (Verification of Payee)"))
    elif vop == "no_match":
        risk.append(("vop_no_match", f"bank says the account belongs to '{holder}', not {supplier_name}"))
    if country == "CY":
        status, _ = register_check(supplier_name, today)
        if status == "active":
            trust.append(("register_active", "active in the company register"))
    if jinius_verified(supplier_name):
        trust.append(("jinius_verified", "verified Jinius business (documents + account validated)"))
    return trust, risk


# ----------------------------------------------------------------- new supplier check (onboarding)
PRESETS = {
    "Genuine new supplier (not on Jinius, another bank)": dict(
        name="Troodos Packaging Supplies Ltd", vat="CY10456789K", iban="CY50005003190196765774221528",
        country="CY", amount=1850.0, urgent=False),
    "Fake look-alike supplier": dict(
        name="Limasol Dairy Supplies Ltd", vat="CY99887766", iban="LT617300010123456789",
        country="CY", amount=12400.0, urgent=True),
    "Prime Dairy Equipment (today's queue)": dict(
        name="Prime Dairy Equipment Ltd", vat="", iban="CY79262122109549248632001764",
        country="CY", amount=7800.0, urgent=True),
}


def check_new_supplier(name: str, vat: str, iban: str, country: str, amount: float, urgent: bool,
                       today: pd.Timestamp, approval_limit: float = 5_000) -> dict:
    """Checklist for a supplier we have never paid. Same points as the payment check."""
    from fraud import WEIGHTS

    rows, risk, trust_pts = [], 0, 0
    ident = WEIGHTS["new_supplier_7d"] + WEIGHTS["first_payment"]
    risk += ident
    rows.append(("New supplier, first payment", "➖", "normal for a growing business", f"+{ident}"))

    vop, holder = vop_check(name, iban)
    if vop == "match":
        trust_pts += TRUST_POINTS["vop_match"]
        rows.append(("Name ↔ IBAN (Verification of Payee)", "✅", f"account holder: {holder}",
                     f"−{TRUST_POINTS['vop_match']}"))
    elif vop == "no_match":
        risk += 40
        rows.append(("Name ↔ IBAN (Verification of Payee)", "❌", f"account belongs to '{holder}'", "+40"))
    else:
        rows.append(("Name ↔ IBAN (Verification of Payee)", "➖", "payee bank did not answer", "0"))

    status, detail = register_check(name, today)
    if status == "active":
        trust_pts += TRUST_POINTS["register_active"]
        rows.append(("Company register", "✅", detail, f"−{TRUST_POINTS['register_active']}"))
    elif status == "recent":
        risk += WEIGHTS["registered_recently"]
        rows.append(("Company register", "⚠️", detail, f"+{WEIGHTS['registered_recently']}"))
    elif status == "struck_off":
        risk += WEIGHTS["struck_off"]
        rows.append(("Company register", "❌", detail, f"+{WEIGHTS['struck_off']}"))
    else:
        risk += WEIGHTS["not_in_register"]
        rows.append(("Company register", "❌", detail, f"+{WEIGHTS['not_in_register']}"))

    vstat, vdetail = vat_check(vat, name)
    if vstat == "valid":
        trust_pts += TRUST_POINTS["vat_valid"]
        rows.append(("VAT number (VIES)", "✅", vdetail, f"−{TRUST_POINTS['vat_valid']}"))
    elif vstat == "invalid":
        risk += 20
        rows.append(("VAT number (VIES)", "❌", vdetail, "+20"))
    else:
        rows.append(("VAT number (VIES)", "➖", vdetail, "0"))

    if jinius_verified(name):
        trust_pts += TRUST_POINTS["jinius_verified"]
        rows.append(("Verified on Jinius", "✅", "documents + bank account validated", f"−{TRUST_POINTS['jinius_verified']}"))
    else:
        rows.append(("Verified on Jinius", "➖", "not on Jinius (that's fine)", "0"))

    if iban[:2] != country:
        risk += WEIGHTS["iban_country_mismatch"]
        rows.append(("Bank country", "❌", f"{country} company, {iban[:2]} bank account",
                     f"+{WEIGHTS['iban_country_mismatch']}"))
    else:
        rows.append(("Bank country", "✅", f"{iban[:2]} account for a {country} company", "0"))

    if urgent:
        risk += WEIGHTS["urgency"]
        rows.append(("Pressure to pay fast", "⚠️", "marked urgent", f"+{WEIGHTS['urgency']}"))
    if amount > approval_limit:
        risk += 10
        rows.append(("Size of first payment", "⚠️", f"€{amount:,.0f} is above the €{approval_limit:,.0f} "
                                                     "approval limit", "+10"))
    else:
        rows.append(("Size of first payment", "✅", f"€{amount:,.0f}", "0"))

    offset = min(trust_pts, ident)              # trust only cancels the 'new supplier' points
    score = max(0, min(100, risk - offset))
    decision = "HOLD" if score >= 60 else "REVIEW" if score >= 30 else "PAY"
    advice = {"PAY": "Genuine supplier: pay normally. After this payment it becomes a trusted supplier.",
              "REVIEW": "Call the supplier on the phone number in the company register before paying.",
              "HOLD": "Do not pay. The evidence does not fit a real supplier. Report to Bank of Cyprus."}[decision]
    return {"checks": pd.DataFrame(rows, columns=["Check", "Result", "Detail", "Points"]),
            "risk": risk, "trust_offset": offset, "score": score, "decision": decision, "advice": advice}
