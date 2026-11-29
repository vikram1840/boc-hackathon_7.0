# ☕ Kalimera
**Your business, checked before your first coffee.**
Cash-flow planning and payment protection for small businesses, a Bank of Cyprus feature inside Jinius.

Bank of Cyprus Fintech Hackathon 7.0 · team `tid-07`

---

## The problem
Small businesses find out too late.
- **Customers pay late. Payroll cannot wait.** The bank statement shows the past, so the cash gap appears on salary day.
- **One fake email empties the account.** "Our bank details have changed": the invoice is real, the IBAN is not.

## The solution
Kalimera gives the owner three answers every morning, and gives the accountant the details behind them.

| Page | The owner's question | What Kalimera does |
|---|---|---|
| ☕ Today | What needs me today? | Three cards: cash, payment safety, money owed. One button each. |
| 💶 My money plan | Will I have enough money? | 60-day forecast, a one-click Bank of Cyprus fix (invoice advance on Jinius invoices + short overdraft), and "what if" questions on the same chart. |
| 👥 Customers | Who owes me money? | Late payers ranked by who to call first, with an AI-written reminder in Greek or English. |
| 🏭 Suppliers | Is it safe to pay? | Every supplier payment marked ✅ safe / ⚠️ check / 🛑 don't pay, with the reason and what to do. New-supplier check. History log. |
| ⚙️ Connected accounts | | Live Bank of Cyprus open banking sandbox and Jinius API connections. |

Plus **Ask Kalimera**, a chat assistant that answers questions about cash, customers and payments in Greek or English.
Every page has a "Details for your accountant" section; the sidebar switch "Accountant view" opens them all.

**Design rule: Python computes, the AI only explains.** All numbers come from the forecast and the checks; the AI never invents figures.

## Run it
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add your own keys (optional: the demo runs without them)
streamlit run app_v3.py           # latest version (owner-first, English + Greek)
```
Older versions kept for reference: `app_v2.py` (story version), `app.py` (first full version).

Without API keys the app runs on the demo data. With keys:
- `ANTHROPIC_API_KEY` enables Ask Kalimera and AI-written reminders
- `BOC_*` connects the Bank of Cyprus PSD2 sandbox (`python src/adapters/boc.py connect`)
- `JINIUS_*` connects the Jinius Integrations API (`python src/adapters/jinius.py test`)

## How it works
```
Bank of Cyprus open banking ─┐
Jinius invoices ─────────────┼─► adapters ─► 8 standard tables ─► engines ─► Streamlit app
Demo CSV / ERP upload ───────┘                                  (forecast, fraud, plan)   └─► AI explains
```
| Path | What |
|---|---|
| `app_v3.py` | The app (latest) |
| `src/forecast.py` | 60-day direct-method cash forecast |
| `src/actions.py` | "Fix my cash gap": invoice financing + overdraft plan |
| `src/whatif.py` | What-if scenarios |
| `src/receivables.py` | Customer payment behaviour, ratings, reminder tone |
| `src/fraud.py`, `src/trust.py`, `src/supplier_check.py`, `src/fraud_log.py` | Supplier payment checks (bank-detail changes, duplicates, unusual amounts, new suppliers, Verification of Payee, company register), known-facts check, decision log |
| `src/copilot.py` | Ask Kalimera (Anthropic Claude with tool calls into the engines) |
| `src/adapters/boc.py`, `src/adapters/jinius.py` | Bank of Cyprus PSD2 sandbox and Jinius API adapters |
| `src/generate_data.py`, `src/loader.py` | Demo data for Kyriakou Dairy (fictional) and the single data loader |
| `data/` | Demo tables, open-data sample (company register), API sample responses |

## Technology
Python 3.12 · Streamlit · pandas · Plotly · REST/OAuth2 · Bank of Cyprus Open Banking (PSD2) sandbox · Jinius Integrations API · Anthropic Claude API · Cyprus company register (open data sample) · EU VIES VAT check (simulated)

## Notes
- Kyriakou Dairy and all people, companies and figures in the demo data are fictional.
- Verification of Payee, VAT checks and financing terms are simulated or illustrative, not a Bank of Cyprus offer.
- No secrets are stored in the repository: keys live in `.env`, which is git-ignored.
