"""
adapters/jinius.py: Jinius Integrations API (integration environment), from the Jinius API guide.

  Auth      POST {base}/oauth/token   grant_type=client_credentials, client_id, client_secret  -> JWT
  Invoices  GET  /v3/invoices/receivable   invoices WE issued (our customers owe us)   -> sales side
            GET  /v3/invoices/payable      invoices issued TO us (we owe suppliers)     -> purchase side
            POST /v3/invoices              create an invoice as issuer (demo seeding)
  Lookup    GET  /v3/legalEntities?CompanyRegistrationNumber=...   find a business's VAT / TIN
  Statuses  WaitingApproval · Approved · InReview · Paid · Rejected · Voided

.env:
    JINIUS_CLIENT_ID=...          (Developer settings of Kyriakou Dairy Ltd)
    JINIUS_CLIENT_SECRET=...
    JINIUS_OWN_CRN=HE......       (Kyriakou Dairy's registration number, as entered in Jinius)
    JINIUS_OWN_TIN=.........      (Kyriakou Dairy's tax id, as entered in Jinius)
    JINIUS_OWN_VAT=...            (optional)

Commands:
    python src/adapters/jinius.py test     token + receivable/payable invoices, saved to data/api_samples/
    python src/adapters/jinius.py seed     create demo sales invoices from Kyriakou Dairy to our test customers
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import config  # noqa: E402

BASE = config.get("JINIUS_BASE_URL", "https://api.integration.platform.cy")
SAMPLES = ROOT / "data" / "api_samples"
OPEN = {"WaitingApproval", "Approved", "InReview"}

# Our test customers registered on Jinius: (registration number, tax id) as we entered them
TEST_CUSTOMERS = {"Coral Bay Resort Ltd": ("HE999101", "99999101X"),
                  "Taverna Psarou Ltd": ("HE999102", "99999102X"),
                  "Alpha Supermarkets Ltd": ("HE999103", "99999103X")}


def _save(name: str, body):
    SAMPLES.mkdir(parents=True, exist_ok=True)
    (SAMPLES / f"{name}.json").write_text(json.dumps(body, indent=2, default=str))


def token() -> str:
    cid, sec = config.get("JINIUS_CLIENT_ID"), config.get("JINIUS_CLIENT_SECRET")
    if not cid or not sec:
        raise SystemExit("Add JINIUS_CLIENT_ID and JINIUS_CLIENT_SECRET to .env")
    r = requests.post(f"{BASE}/oauth/token", timeout=30,
                      data={"grant_type": "client_credentials", "client_id": cid, "client_secret": sec})
    print(f"  -> token HTTP {r.status_code}")
    if not r.ok:
        raise SystemExit(f"Jinius token failed: {r.text[:300]}")
    return r.json()["access_token"]


def _get(tok: str, path: str, params: dict | None = None):
    r = requests.get(f"{BASE}{path}", headers={"Authorization": f"Bearer {tok}"}, params=params or {}, timeout=30)
    if not r.ok:
        print(f"  -> GET {path} HTTP {r.status_code}: {r.text[:300]}")
        return None
    return r.json()


def invoices(tok: str, side: str) -> list:
    """side = 'receivable' (we issued) or 'payable' (issued to us). All pages."""
    out, page = [], 1
    while True:
        body = _get(tok, f"/v3/invoices/{side}", {"page": page, "pageSize": 100})
        if not body:
            break
        out += body.get("documents") or []
        pr = body.get("pageResponse") or {}
        if page >= (pr.get("totalPages") or 1):
            break
        page += 1
    _save(f"jinius_{side}", out)
    print(f"  -> {side}: {len(out)} invoices")
    return out


def legal_entity(tok: str, crn: str, tin: str, vat: str | None = None) -> dict | None:
    """Jinius needs at least two of CRN / TIN / VAT to search."""
    params = {"CompanyRegistrationNumber": crn, "TaxIdentificationNumber": tin}
    if vat:
        params["VatNumber"] = vat
    body = _get(tok, "/v3/legalEntities", params)
    les = (body or {}).get("legalEntities") or []
    return les[0] if les else None


# ---------------------------------------------------------------- mapping to our tables
def to_table(docs: list, side: str, today: date | None = None) -> pd.DataFrame:
    """Jinius documents -> rows like our sales_invoices / purchase_invoices, plus days overdue."""
    today = pd.Timestamp(today or date.today())
    rows = []
    for d in docs:
        party = (d.get("recipientLegalEntityDetails" if side == "receivable" else "issuerLegalEntityDetails")
                 or {}).get("registeredBusinessName")
        due = pd.to_datetime(d.get("dueDate"), errors="coerce", utc=True)
        due = due.tz_localize(None) if pd.notna(due) else pd.NaT
        status = d.get("status", "")
        paid = sum(float(p.get("amount") or 0) for p in d.get("payments") or []
                   if str(p.get("status", "Successful")).lower() in ("successful", "accepted", ""))
        rows.append({
            "invoice_id": d.get("documentNumber"),
            "party": party,
            "issue_date": pd.to_datetime(d.get("issueDate"), errors="coerce", utc=True).tz_localize(None)
            if d.get("issueDate") else pd.NaT,
            "due_date": due,
            "amount": float(d.get("totalAmount") or 0),
            "paid_so_far": paid,
            "jinius_status": status,
            "status": "paid" if status == "Paid" else "open" if status in OPEN else status.lower(),
            "days_overdue": int((today - due).days) if pd.notna(due) and status in OPEN and today > due else 0,
            "jinius_id": d.get("id"),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- demo seeding
def _doc(number: str, issue: date, due: date, issuer: dict, recipient: dict, amount_net: float,
         description: str) -> dict:
    qty = max(1, int(round(amount_net / 9.5)))              # whole kg so quantity x price = net exactly
    amount_net = round(qty * 9.5, 2)
    vat = round(amount_net * 0.05, 2)                      # halloumi: reduced 5% VAT rate in Cyprus
    total = round(amount_net + vat, 2)
    return {
        "documentNumber": number, "issueDate": f"{issue}T08:00:00Z", "dueDate": f"{due}T08:00:00Z",
        "description": description, "currency": "EUR",
        "issuerVatNumber": issuer.get("vatNumber") or "", "issuerTaxIdNumber": issuer.get("taxIdNumber") or "",
        "issuerCompanyRegistrationNumber": issuer.get("companyRegistrationNumber") or "",
        "issuerBusinessUnitId": "", "issuerBusinessUnitIdentifiers": [],
        "recipientVatNumber": recipient.get("vatNumber") or "",
        "recipientTaxIdNumber": recipient.get("taxIdNumber") or "",
        "recipientCompanyRegistrationNumber": recipient.get("companyRegistrationNumber") or "",
        "recipientBusinessUnitId": "", "recipientBusinessUnitIdentifiers": [],
        "lineItems": [{"code": "HAL-01", "description": "Halloumi, 1 kg packs", "quantity": qty,
                       "unit": "Kilos", "price": 9.5, "discountPercentage": 0, "discount": 0,
                       "taxPercentage": "FivePercent", "lineTotal": total, "taxAmount": vat}],
        "net": amount_net, "vatAmount": vat, "totalAmount": total, "discount": 0, "initial": amount_net,
        "documents": [], "payments": [], "supportingFilesIds": [],
    }


def seed():
    tok = token()
    own_crn, own_tin = config.get("JINIUS_OWN_CRN"), config.get("JINIUS_OWN_TIN")
    if not own_crn or not own_tin:
        raise SystemExit("Add JINIUS_OWN_CRN and JINIUS_OWN_TIN (Kyriakou Dairy's registration number and "
                         "tax id, exactly as entered in Jinius) to .env")
    own_vat = config.get("JINIUS_OWN_VAT") or ""
    me = legal_entity(tok, own_crn, own_tin) or {}
    issuer = {"companyRegistrationNumber": me.get("companyRegistrationNumber") or own_crn,
              "taxIdNumber": me.get("taxIdNumber") or own_tin, "vatNumber": me.get("vatNumber") or own_vat}
    print(f"  issuer: {me.get('name') or '(not confirmed by search)'}  CRN {issuer['companyRegistrationNumber']}"
          f"  TIN {issuer['taxIdNumber']}  VAT {issuer['vatNumber'] or '-'}")
    today = date.today()
    plan = [  # (customer, invoice no, days ago issued, terms, net, description); Coral Bay already well overdue
        ("Coral Bay Resort Ltd", "KD-J-0001", 75, 30, 2380.0, "Halloumi for September"),
        ("Coral Bay Resort Ltd", "KD-J-0002", 45, 30, 2465.0, "Halloumi for October"),
        ("Taverna Psarou Ltd", "KD-J-0003", 40, 30, 610.0, "Halloumi for the taverna"),
        ("Alpha Supermarkets Ltd", "KD-J-0004", 20, 60, 7140.0, "Supermarket order"),
        ("Alpha Supermarkets Ltd", "KD-J-0005", 5, 60, 7310.0, "Supermarket order"),
    ]
    for cust, no, ago, terms, net, desc in plan:
        crn, tin = TEST_CUSTOMERS[cust]
        found = legal_entity(tok, crn, tin) or {}
        rec = {"companyRegistrationNumber": found.get("companyRegistrationNumber") or crn,
               "taxIdNumber": found.get("taxIdNumber") or tin, "vatNumber": found.get("vatNumber") or ""}
        issue = today - timedelta(days=ago)
        body = _doc(no, issue, issue + timedelta(days=terms), issuer, rec, net, desc)
        r = requests.post(f"{BASE}/v3/invoices", headers={"Authorization": f"Bearer {tok}"}, json=body, timeout=30)
        print(f"  {no} -> {cust}{'' if found else ' (search found nothing)'}: HTTP {r.status_code} "
              f"{'' if r.ok else r.text[:300]}")


def test():
    tok = token()
    rec, pay = invoices(tok, "receivable"), invoices(tok, "payable")
    for side, docs in (("receivable", rec), ("payable", pay)):
        df = to_table(docs, side)
        if len(df):
            print(f"\n  {side}:\n" + df[["invoice_id", "party", "due_date", "amount", "jinius_status",
                                          "days_overdue"]].to_string(index=False))


if __name__ == "__main__":
    {"seed": seed, "test": test}.get(sys.argv[1] if len(sys.argv) > 1 else "test", test)()
