"""
copilot.py: Module M5, "Ask the copilot".

Principle: Python computes, the AI explains.
Claude never sees raw tables and never does arithmetic itself. It calls our tools
(forecast, late payers, payment checks, what-if) and turns their exact numbers into
a short, plain-language answer for the business owner.
"""

from __future__ import annotations

import json

import pandas as pd

import config
from forecast import balance_on, build_forecast
from fraud import held_invoice_numbers, score_payments
from loader import TODAY
from receivables import late_payer_list

MODEL = config.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

SYSTEM = f"""You are the Cash & Safety Copilot, a Bank of Cyprus assistant inside Jinius.
You help Andreas Kyriakou, owner of Kyriakou Dairy Ltd (a halloumi producer near Limassol).
Today is {TODAY:%A %d %B %Y}. Amounts are in EUR.

Rules:
- Always get numbers from the tools. Never invent or estimate figures yourself.
- Answer in 2-5 short sentences of plain language a busy owner understands. No jargon.
- Lead with the direct answer (yes / no / the date / the amount), then the main reason.
- When cash is short, use the cash_gap_plan tool and recommend its concrete steps (chase the abnormal
  late payer, Bank of Cyprus invoice financing, a temporary overdraft), with the exact amounts.
- Suspicious supplier payments are on hold by default. Never advise paying a HOLD payment
  without verifying the supplier by phone on a number already on file.
"""

TOOLS = [
    {"name": "cash_forecast_summary",
     "description": "60-day cash forecast summary: balance today, lowest balance and date, first negative "
                    "date, days below zero, receipts at risk, and the main drivers.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "balance_on_date",
     "description": "Forecast end-of-day balance on a date (YYYY-MM-DD) within the next 60 days, "
                    "plus the money in and out expected that day.",
     "input_schema": {"type": "object", "properties": {"date": {"type": "string"}}, "required": ["date"]}},
    {"name": "late_payers",
     "description": "Customers who owe money and need a reminder: overdue amount, days overdue, usual delay, "
                    "whether it is abnormal for them, grade, and suggested reminder tone.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "payment_checks",
     "description": "Fraud check of every supplier payment waiting for approval: decision (PAY/REVIEW/HOLD), "
                    "risk score 0-100 and the reasons.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "cash_gap_plan",
     "description": "Concrete plan to close the cash gap: steps (chase late payer, Bank of Cyprus invoice "
                    "financing on chosen invoices, temporary overdraft), amounts, fees, and the lowest "
                    "balance after the plan.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "what_if",
     "description": "Test a scenario on the 60-day forecast and compare with today's forecast. Use for any "
                    "'what if' question. Customer and supplier names must match the forecast's names.",
     "input_schema": {"type": "object", "properties": {
         "customer_delay": {"type": "object", "description": "customer name -> extra days they pay later",
                            "additionalProperties": {"type": "integer"}},
         "customer_lost": {"type": "array", "items": {"type": "string"},
                           "description": "customers who stop paying"},
         "collect_at_risk": {"type": "string", "description": "YYYY-MM-DD the abnormal late payer pays its overdue"},
         "sales_change_pct": {"type": "integer", "description": "future sales change in %, e.g. 20 or -10"},
         "new_monthly_cost": {"type": "array", "items": {}, "description": "[amount EUR, start YYYY-MM-DD]"},
         "one_off": {"type": "array", "items": {}, "description": "[amount EUR, date YYYY-MM-DD]"},
         "supplier_delay": {"type": "object", "additionalProperties": {"type": "integer"},
                            "description": "supplier name -> days paid later"}}}},
    {"name": "what_if_pay_held_payments",
     "description": "Forecast if ALL held/review supplier payments were paid anyway (to show the impact).",
     "input_schema": {"type": "object", "properties": {}}},
]


class Engine:
    """Runs the tools on the current data."""

    def __init__(self, tables: dict):
        self.tables = tables
        self.scored = score_payments(tables)
        self.held = held_invoice_numbers(self.scored)
        self.res = build_forecast(tables, held_invoice_nos=self.held)

    def run(self, name: str, args: dict) -> dict:
        if name == "cash_forecast_summary":
            return self.res.summary
        if name == "balance_on_date":
            day = pd.Timestamp(args["date"])
            ev = self.res.events[self.res.events.date == day]
            return {"date": str(day.date()), "balance": balance_on(self.res, day),
                    "money_in": round(float(ev[ev.amount > 0].amount.sum()), 2),
                    "money_out": round(float(-ev[ev.amount < 0].amount.sum()), 2),
                    "items": ev[["party", "detail", "amount"]].round(2).to_dict("records")}
        if name == "late_payers":
            cols = ["name", "overdue_amount", "max_days_overdue", "usual_delay", "abnormal", "grade",
                    "reminder_tone", "why"]
            return {"late_payers": late_payer_list(self.tables)[cols].round(2).to_dict("records")}
        if name == "payment_checks":
            cols = ["payment_id", "supplier", "amount", "decision", "risk_score", "reasons", "trust", "trust_status"]
            return {"payments": self.scored[cols].round(2).to_dict("records")}
        if name == "cash_gap_plan":
            from actions import build_gap_plan
            plan = build_gap_plan(self.res, self.tables)
            return {"steps": plan.steps, "summary": plan.summary,
                    "financed_invoices": plan.financed.to_dict("records")}
        if name == "what_if":
            from whatif import _summary, apply_whatif, verdict
            w = apply_whatif(self.res, args)
            base = _summary(self.res.daily, self.res.summary["start_balance"])
            return {"verdict": verdict(base, w.summary), "changes": w.changes,
                    "today": base, "what_if": w.summary,
                    "known_customers": sorted(self.res.events[self.res.events.amount > 0].party.unique())}
        if name == "what_if_pay_held_payments":
            return {"if_all_paid": build_forecast(self.tables).summary,
                    "with_holds": self.res.summary}
        return {"error": f"unknown tool {name}"}


def _client():
    import anthropic
    return anthropic.Anthropic(api_key=config.get("ANTHROPIC_API_KEY"))


def _system(language: str) -> str:
    if language.lower().startswith("greek"):
        return SYSTEM + "\n- Answer in Greek (Ελληνικά), natural for a Cypriot business owner. Keep amounts in €."
    return SYSTEM + "\n- Answer in English."


def _text(content) -> str:
    return "\n".join(b.text for b in content if getattr(b, "type", None) == "text").strip()


def draft_reminder(payer: dict, language: str = "English", client=None) -> str:
    """Draft a payment reminder email in the right tone (friendly / firm / final). Numbers come from payer."""
    client = client or _client()
    prompt = (f"Write a short payment reminder email from Andreas Kyriakou (Kyriakou Dairy Ltd) to "
              f"{payer['name']}. Tone: {payer['reminder_tone']}. Overdue amount: €{payer['overdue_amount']:,.2f}, "
              f"oldest invoice {payer['max_days_overdue']} days overdue. They are a valued customer. "
              f"Include a subject line. Under 120 words. Language: {language}. "
              f"Use only these facts; do not invent invoice numbers or dates.")
    r = client.messages.create(model=MODEL, max_tokens=1200, messages=[{"role": "user", "content": prompt}])
    return _text(r.content)


def ask(question: str, history: list, engine: Engine, client=None,
        language: str = "English") -> tuple[str, list, list]:
    """Send a question; let Claude call tools until it answers.
    Returns (answer_text, updated_history, tools_used)."""
    client = client or _client()
    messages = history + [{"role": "user", "content": question}]
    used = []
    for _ in range(6):                                  # at most 6 tool rounds
        r = client.messages.create(model=MODEL, max_tokens=1500, system=_system(language),
                                   tools=TOOLS, messages=messages)
        messages.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            break
        results = []
        for block in r.content:
            if block.type == "tool_use":
                used.append(block.name)
                out = engine.run(block.name, block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": json.dumps(out, default=str)})
        messages.append({"role": "user", "content": results})
    answer = _text(messages[-1]["content"])
    return answer or "Sorry, I couldn't produce an answer.", messages, used


if __name__ == "__main__":
    from loader import load_tables
    eng = Engine(load_tables())
    q = "Can I pay salaries on the 28th?"
    print("Q:", q)
    a, _, tools = ask(q, [], eng)
    print("A:", a)
    print("(tools used:", ", ".join(tools), ")")
