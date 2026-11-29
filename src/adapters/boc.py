"""
adapters/boc.py: Bank of Cyprus PSD2 sandbox, following BoC's step-by-step guide exactly.

ONE-TIME CONNECT (interactive, about 3 minutes):
    python src/adapters/boc.py connect

  0. Portal: app redirect URL must be exactly  https://localhost/   (with the trailing slash)
     .env:  BOC_CLIENT_ID=...  BOC_CLIENT_SECRET=...  BOC_REDIRECT_URI=https://localhost/
  1. Client token        POST /oauth2/token   grant_type=client_credentials, scope=TPPOAuth2Security
  2. Subscription        POST /v1/subscriptions                       -> PENDING
  3. Consent (browser)   /oauth2/authorize?...  OPEN ONCE, no reload / Back / second tab
                         login 999999 / 112233, tick accounts, Submit, OTP 123456, Confirm
  4. Copy the code       https://localhost/?code=...   (the page fails to load: that's normal)
  5. User token          POST /oauth2/token   grant_type=authorization_code (+ redirect_uri)
  6. Activate            PATCH /v1/subscriptions/{id} with the USER token  -> ACTV
  7. Read                GET /v1/accounts (+ statement) with the CLIENT token + subscriptionId header

Activated in Postman instead (BoC's collection)? Give the app that subscription:
    python src/adapters/boc.py use Subid000001-XXXXXXXXXXXXX

The subscriptionId is saved to data/boc_session.json (lasts ~90 days), so afterwards the app can
read live data with only a fresh client token:
    python src/adapters/boc.py test        # list accounts + latest transactions
"""

from __future__ import annotations

import json
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import config  # noqa: E402

BASE = "https://sandbox-apis.bankofcyprus.com/df-boc-org-sb/sb/psd2"
SESSION = ROOT / "data" / "boc_session.json"
SAMPLES = ROOT / "data" / "api_samples"
SUB_BODY = {
    "accounts": {"transactionHistory": True, "balance": True, "details": True, "checkFundsAvailability": True},
    "payments": {"limit": 99999999, "currency": "EUR", "amount": 999999999},
}


# ---------------------------------------------------------------- helpers
def _env() -> dict:
    env = {k: config.get(k) for k in ("BOC_CLIENT_ID", "BOC_CLIENT_SECRET", "BOC_REDIRECT_URI")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        raise SystemExit(f"Missing in .env: {', '.join(missing)}")
    if env["BOC_REDIRECT_URI"] != "https://localhost/":
        print(f"  note: BOC_REDIRECT_URI is '{env['BOC_REDIRECT_URI']}'. The BoC guide requires exactly "
              f"'https://localhost/' in BOTH the portal and .env.")
    return env


def _headers(token: str, subscription_id: str | None = None) -> dict:
    h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
         "journeyId": str(uuid.uuid4()), "timeStamp": str(int(time.time()))}
    if subscription_id:
        h["subscriptionId"] = subscription_id
    return h


def _save(name: str, r: requests.Response):
    SAMPLES.mkdir(parents=True, exist_ok=True)
    try:
        body = r.json()
    except ValueError:
        body = {"raw_text": r.text}
    if not name.startswith("token"):                 # never store tokens
        (SAMPLES / f"{name}.json").write_text(json.dumps(body, indent=2))
    print(f"  -> HTTP {r.status_code} ({name})")
    if not r.ok:
        print("     ", json.dumps(body)[:300])
    return body


def _one(body):
    """Some responses are one object, some a one-item list."""
    return body[0] if isinstance(body, list) and body else body


# ---------------------------------------------------------------- API steps
def client_token(env: dict | None = None) -> str:
    env = env or _env()
    r = requests.post(f"{BASE}/oauth2/token", timeout=30, data={
        "grant_type": "client_credentials", "client_id": env["BOC_CLIENT_ID"],
        "client_secret": env["BOC_CLIENT_SECRET"], "scope": "TPPOAuth2Security"})
    body = _save("token_client", r)
    if not r.ok:
        raise SystemExit("Client token failed: check Client ID/secret (and that the app is subscribed to both products).")
    return body["access_token"]


def create_subscription(ctoken: str) -> str:
    r = requests.post(f"{BASE}/v1/subscriptions", headers=_headers(ctoken), json=SUB_BODY, timeout=30)
    body = _one(_save("subscription_created", r))
    if not r.ok or not body.get("subscriptionId"):
        raise SystemExit("Could not create a subscription.")
    print(f"     subscriptionId {body['subscriptionId']}  status {body.get('status')}")
    return body["subscriptionId"]


def authorize_url(env: dict, subscription_id: str) -> str:
    q = {"response_type": "code", "redirect_uri": env["BOC_REDIRECT_URI"], "scope": "UserOAuth2Security",
         "client_id": env["BOC_CLIENT_ID"], "subscriptionid": subscription_id}
    return f"{BASE}/oauth2/authorize?{urlencode(q)}"


def user_token(env: dict, code: str) -> str:
    r = requests.post(f"{BASE}/oauth2/token", timeout=30, data={
        "grant_type": "authorization_code", "client_id": env["BOC_CLIENT_ID"],
        "client_secret": env["BOC_CLIENT_SECRET"], "code": code, "scope": "UserOAuth2Security",
        "redirect_uri": env["BOC_REDIRECT_URI"]})
    body = _save("token_user", r)
    if not r.ok:
        raise SystemExit("User token failed: the code is single-use and short-lived. Start again with "
                         "'python src/adapters/boc.py connect' (it creates a new subscription).")
    return body["access_token"]


def activate(utoken: str, subscription_id: str) -> dict:
    r = requests.patch(f"{BASE}/v1/subscriptions/{subscription_id}", headers=_headers(utoken),
                       json=SUB_BODY, timeout=30)
    body = _one(_save("subscription_activated", r))
    print(f"     status {body.get('status') if isinstance(body, dict) else '?'}")
    return body


def accounts(ctoken: str, subscription_id: str) -> list:
    r = requests.get(f"{BASE}/v1/accounts", headers=_headers(ctoken, subscription_id), timeout=30)
    body = _save("accounts", r)
    if not r.ok:
        raise SystemExit("Reading accounts failed (403 = wrong token: accounts need the CLIENT token).")
    return body if isinstance(body, list) else body.get("accounts", [body])


def balance(ctoken: str, subscription_id: str, account_id: str):
    r = requests.get(f"{BASE}/v1/accounts/{account_id}/balance", headers=_headers(ctoken, subscription_id), timeout=30)
    return _one(_save(f"balance_{account_id}", r)) if r.ok else None


def statement(ctoken: str, subscription_id: str, account_id: str,
              start: str = "01/01/2024", end: str | None = None, max_count: int = 200) -> dict:
    end = end or date.today().strftime("%d/%m/%Y")
    r = requests.get(f"{BASE}/v1/accounts/{account_id}/statement", headers=_headers(ctoken, subscription_id),
                     params={"startDate": start, "endDate": end, "maxCount": max_count}, timeout=30)
    return _save(f"statement_{account_id}", r)


# ---------------------------------------------------------------- mapping to our table
def statement_to_bank_transactions(stmt: dict, account: dict) -> pd.DataFrame:
    """BoC statement JSON -> our bank_transactions columns. Optional BoC fields default to empty."""
    rows = stmt.get("transaction", []) if isinstance(stmt, dict) else []
    tx = pd.json_normalize(rows)

    def col(*names):
        for n in names:
            if n in tx.columns:
                return tx[n]
        return pd.Series([None] * len(tx))

    dc = col("dcInd").fillna("").astype(str).str.upper()
    sign = dc.map(lambda d: -1 if d.startswith("D") else 1)
    df = pd.DataFrame({
        "txn_id": col("id"),
        "date": pd.to_datetime(col("postingDate", "valueDate"), format="%d/%m/%Y", errors="coerce"),
        "amount": pd.to_numeric(col("transactionAmount.amount"), errors="coerce") * sign,
        "counterparty": col("merchant.name", "counterParty.name"),
        "counterparty_iban": col("counterParty.accountId"),
        "category": col("transactionType"),
        "reference": col("description"),
        "balance_after": pd.to_numeric(col("balance.amount", "runningBalance.amount"), errors="coerce"),
        "account_iban": account.get("IBAN") or account.get("iban") or account.get("accountId"),
    })
    return df.sort_values("date", kind="stable").reset_index(drop=True)


def load_bank_transactions(account_id: str | None = None) -> pd.DataFrame:
    """Live: fresh client token + saved subscription -> statement of one account, in our columns."""
    if not SESSION.exists():
        raise RuntimeError("Not connected yet: run 'python src/adapters/boc.py connect' first.")
    sub = json.loads(SESSION.read_text())["subscriptionId"]
    tok = client_token()
    accs = accounts(tok, sub)
    acc = next((a for a in accs if a.get("accountId") == account_id), accs[0])
    return statement_to_bank_transactions(statement(tok, sub, acc["accountId"]), acc)


# ---------------------------------------------------------------- CLI
def connect():
    env = _env()
    print("\n1) Client token")
    ctok = client_token(env)
    print("\n2) Create subscription (PENDING)")
    sub = create_subscription(ctok)
    url = authorize_url(env, sub)
    print("\n3) Consent: open this link ONCE in your browser (no reload, no Back, no second tab):\n")
    print("   " + url + "\n")
    print("   Log in 999999 / 112233 -> leave toggles on -> tick the accounts -> Submit")
    print("   -> OTP 123456 -> Confirm. If an 'Open xdg-open' / 'forward:login' dialog appears: Cancel.")
    print("   You land on https://localhost/?code=...  The page fails to load: that's normal.\n")
    pasted = input("4) Paste the address from the browser bar (or just the code): ").strip()
    q = parse_qs(urlparse(pasted).query)
    if "error" in q:
        raise SystemExit(f"BoC returned error={q['error'][0]}. Run connect again (new subscription), "
                         "and do the consent once, cleanly.")
    code = q.get("code", [pasted])[0]
    print("\n5) User token")
    utok = user_token(env, code)
    print("\n6) Activate subscription (should become ACTV)")
    activate(utok, sub)
    SESSION.write_text(json.dumps({"subscriptionId": sub, "connected_at": time.strftime("%Y-%m-%d %H:%M")}))
    print(f"     saved subscription to {SESSION.relative_to(ROOT)} (valid ~90 days)")
    print("\n7) Read accounts with the client token")
    test(ctok, sub)


def use(subscription_id: str):
    """Use a subscription activated elsewhere (e.g. in BoC's Postman collection): save it, then test."""
    SESSION.write_text(json.dumps({"subscriptionId": subscription_id.strip(),
                                   "connected_at": time.strftime("%Y-%m-%d %H:%M"), "via": "postman"}))
    print(f"Saved subscription {subscription_id.strip()} to {SESSION.relative_to(ROOT)}")
    test()


def test(ctok: str | None = None, sub: str | None = None):
    if not sub and not SESSION.exists():
        raise SystemExit("No subscription saved. Run: python src/adapters/boc.py use <subscriptionId>")
    sub = sub or json.loads(SESSION.read_text())["subscriptionId"]
    ctok = ctok or client_token()
    accs = accounts(ctok, sub)
    for a in accs:
        b = balance(ctok, sub, a.get("accountId"))
        bal = b.get("balances", [b])[0] if isinstance(b, dict) and b.get("balances") else b
        amount = (bal or {}).get("amount") if isinstance(bal, dict) else None
        print(f"   {a.get('accountId')}  {a.get('accountName', '')}  {a.get('accountType', '')}  "
              f"{a.get('IBAN', '')}  balance: {amount if amount is not None else '(see balance json)'}")
    first = accs[0]
    df = statement_to_bank_transactions(statement(ctok, sub, first["accountId"]), first)
    print(f"\n   Statement {first['accountId']}: {len(df)} transactions")
    print(df.tail(8).to_string(index=False))
    out = SAMPLES / f"bank_transactions_{first['accountId']}.csv"
    df.to_csv(out, index=False)
    print(f"\n   saved in our table format -> {out.relative_to(ROOT)}")


def status(subscription_id: str | None = None):
    """Evidence for the BoC team: is the client token valid, and what state is the subscription in?"""
    env = _env()
    r = requests.post(f"{BASE}/oauth2/token", timeout=30, data={
        "grant_type": "client_credentials", "client_id": env["BOC_CLIENT_ID"],
        "client_secret": env["BOC_CLIENT_SECRET"], "scope": "TPPOAuth2Security"})
    body = r.json() if r.ok else {}
    print(f"\nClient ID      : {env['BOC_CLIENT_ID']}")
    print(f"Client token   : HTTP {r.status_code}, token_type={body.get('token_type')}, "
          f"scope={body.get('scope')}, expires_in={body.get('expires_in')}, "
          f"length={len(body.get('access_token', ''))} (token itself not shown)")
    if not r.ok:
        print("               ", r.text[:300])
        return
    if not subscription_id:
        last = SAMPLES / "subscription_created.json"
        subscription_id = _one(json.loads(last.read_text())).get("subscriptionId") if last.exists() else None
    if not subscription_id:
        print("No subscription yet: run connect.")
        return
    r2 = requests.get(f"{BASE}/v1/subscriptions/{subscription_id}",
                      headers=_headers(body["access_token"]), timeout=30)
    sub = _one(_save("subscription_status", r2))
    print(f"Subscription   : {subscription_id}  HTTP {r2.status_code}")
    if isinstance(sub, dict):
        print(f"  status       : {sub.get('status')}")
        print(f"  selected     : {[a.get('accountId') for a in (sub.get('selectedAccounts') or [])]}")
        print(f"  expires      : {sub.get('expirationDate')}")
    print("\nPENDING = consent not completed · INPROGRESS = consent OK, only the code exchange missing · ACTV = done")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "connect"
    if cmd == "status":
        status(sys.argv[2] if len(sys.argv) > 2 else None)
    elif cmd == "use":
        if len(sys.argv) < 3:
            raise SystemExit("Usage: python src/adapters/boc.py use <subscriptionId>")
        use(sys.argv[2])
    else:
        {"connect": connect, "test": test}.get(cmd, connect)()
