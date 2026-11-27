# Cash & Safety Copilot · BoC Fintech Hackathon 7.0

An AI assistant inside Jinius that uses Bank of Cyprus account data and Jinius invoices to warn
small businesses weeks ahead when they will run short of cash, chase late-paying customers,
and stop suspicious supplier payments before they leave the account.

## Run it
```
source ~/venvs/copilot/bin/activate
pip install -r requirements.txt
python src/generate_data.py      # creates the demo data in data/
python src/loader.py             # checks the data loads (balance today ~EUR 15,990)
```

## Project structure
| Path | What |
|---|---|
| `src/generate_data.py` | Mock data for the demo business, Kyriakou Dairy (fictional) |
| `src/loader.py` | Single entry point for data: demo CSV now, BoC / Jinius adapters next |
| `src/adapters/` | BoC open banking and Jinius API adapters |
| `data/` | The 8 tables (customers, suppliers, invoices, bank transactions, payment queue) |

All company names and figures in the demo data are fictional.
