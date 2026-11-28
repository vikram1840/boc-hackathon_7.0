"""
app.py: Cash & Safety Copilot (Streamlit).  Run:  streamlit run app.py

Screens
  1. Overview          : balance today, 60-day forecast, why the gap happens
  2. Late payers       : who owes money, who is abnormally late, reminder tone
  3. Payment protection: fraud score for every queued supplier payment (PAY / REVIEW / HOLD)
  4. Ask the copilot   : plain-language questions (AI, next step)
  5. Connected data    : which sources feed the copilot (demo CSV, BoC, Jinius)
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from actions import build_gap_plan                        # noqa: E402
from forecast import build_forecast                      # noqa: E402
from fraud import held_invoice_numbers, score_payments   # noqa: E402
from loader import TODAY, current_balance, load_tables   # noqa: E402
from receivables import late_payer_list, payer_scores    # noqa: E402

# Streamlit >= 1.46 uses width="stretch"; older versions use use_container_width=True
_ver = tuple(int(x) for x in st.__version__.split(".")[:2])
WIDE = {"width": "stretch"} if _ver >= (1, 46) else {"use_container_width": True}

BLUE, GREY, DARK, SOFT = "#A9C4DE", "#C9CED6", "#3F6E9A", "#F7F9FB"
st.set_page_config(page_title="Cash & Safety Copilot", page_icon="💶", layout="wide")


@st.cache_data
def get_data():
    tables = load_tables()
    scored = score_payments(tables)
    return tables, scored


def eur(x: float) -> str:
    return f"€{x:,.0f}" if x >= 0 else f"−€{abs(x):,.0f}"


tables, scored = get_data()

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.markdown("### 💶 Cash & Safety")
    st.caption("A Bank of Cyprus feature inside Jinius")
    st.markdown("**Kyriakou Dairy Ltd**  \nHalloumi producer, Limassol")
    st.caption(f"Demo date: {TODAY:%d %B %Y}")
    st.divider()
    apply_holds = st.toggle("Hold suspicious payments", value=True,
                            help="Payments the fraud check flags are kept out of the forecast")
    st.caption("Data: demo (fictional business)")

held = held_invoice_numbers(scored) if apply_holds else set()
res = build_forecast(tables, held_invoice_nos=held)
s = res.summary

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["📈 Overview", "⏰ Late payers", "🛡️ Payment protection", "💬 Ask the copilot", "🔌 Connected data"])

# ---------------------------------------------------------------- 1. Overview
with tab1:
    if s["first_negative_date"]:
        st.error(f"**Heads-up:** your balance is forecast to go negative on "
                 f"**{s['first_negative_date']:%A %d %B}** ({eur(s['lowest_balance'])} at the lowest point, "
                 f"{s['lowest_date']:%d %B}).")
    else:
        st.success("Your balance stays positive for the next 60 days.")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Balance today", eur(s["start_balance"]))
    c2.metric("Lowest in 60 days", eur(s["lowest_balance"]), f"on {s['lowest_date']:%d %b}", delta_color="off")
    c3.metric("Days below zero", s["days_negative"])
    c4.metric("Receipts at risk", eur(s["at_risk_total"]), "not counted", delta_color="off")

    d = res.daily
    fig = go.Figure()
    fig.add_bar(x=d.date, y=d.inflow, name="Money in", marker_color=BLUE)
    fig.add_bar(x=d.date, y=d.outflow, name="Money out", marker_color=GREY)
    fig.add_scatter(x=d.date, y=d.balance, name="Balance", mode="lines", line=dict(color=DARK, width=3))
    fig.add_hline(y=0, line_color="#B0B7C3", line_dash="dot")
    fig.update_layout(barmode="relative", plot_bgcolor=SOFT, paper_bgcolor="white", height=420,
                      yaxis_title="EUR", margin=dict(l=10, r=10, t=10, b=10),
                      legend=dict(orientation="h", y=-0.15))
    st.plotly_chart(fig, **WIDE)

    if s["first_negative_date"] and apply_holds:
        plan = build_gap_plan(res, tables)
        p = plan.summary
        st.markdown("#### 🛠️ Fix my cash gap")
        st.caption("A concrete plan, computed from your invoices and payers. Not just a warning.")
        for i, stp in enumerate(plan.steps, 1):
            st.markdown(f"**{i}. {stp['step']}**  \n{stp['detail']}")

        fig2 = go.Figure()
        fig2.add_scatter(x=plan.daily_before.date, y=plan.daily_before.balance, name="Today's path",
                         line=dict(color="#9AA5B1", width=2, dash="dot"))
        fig2.add_scatter(x=plan.daily_after.date, y=plan.daily_after.balance, name="With BoC financing",
                         line=dict(color=DARK, width=3))
        fig2.add_hline(y=0, line_color="#B0B7C3", line_dash="dot")
        fig2.update_layout(plot_bgcolor=SOFT, paper_bgcolor="white", height=320, yaxis_title="EUR",
                           margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig2, **WIDE)

        with st.container(border=True):
            st.markdown(f"##### 🏦 Bank of Cyprus offer: €{p['advance_total']:,.0f} today "
                        f"+ €{p['overdraft_needed']:,.0f} overdraft")
            st.caption(f"Invoice financing on {p['invoices_financed']} invoices from grade-A customers · "
                       f"estimated fee €{p['fee_total']:,.0f} · repaid automatically when your customers pay")
            st.dataframe(plan.financed.rename(columns={
                "invoice_id": "Invoice", "customer": "Customer", "invoice_amount": "Invoice €",
                "expected_payment": "Customer expected to pay", "advance": "You receive €", "fee": "Fee €"}),
                hide_index=True, **WIDE,
                column_config={c: st.column_config.NumberColumn(format="€%.0f")
                               for c in ["Invoice €", "You receive €", "Fee €"]})
            if st.button("Request financing from Bank of Cyprus", type="primary"):
                st.success("Request sent to your Bank of Cyprus relationship manager (demo). "
                           "Invoices are already verified through Jinius, so no paperwork is needed.")

    st.markdown("#### Why")
    for line in s["drivers"]:
        st.markdown(f"- {line}")
    if apply_holds:
        st.caption(f"{len(held)} suspicious supplier payments are on hold and not included. "
                   "Switch the toggle off to see what happens if they are paid.")

# ---------------------------------------------------------------- 2. Late payers
with tab2:
    late = late_payer_list(tables)
    st.markdown(f"#### {len(late)} customers need a reminder today")
    for r in late.itertuples():
        box = st.error if r.abnormal else st.warning
        box(f"**{r.name}** · {eur(r.overdue_amount)} overdue, up to {r.max_days_overdue} days "
            f"(usually {r.usual_delay:.0f} days late) · grade **{r.grade}** · reminder: **{r.reminder_tone}**")
    st.markdown("#### All customers")
    scores = payer_scores(tables)[["name", "segment", "open_amount", "overdue_amount", "max_days_overdue",
                                   "usual_delay", "reliability", "grade"]]
    st.dataframe(scores.rename(columns={"name": "Customer", "segment": "Type", "open_amount": "Open €",
                                        "overdue_amount": "Overdue €", "max_days_overdue": "Max days overdue",
                                        "usual_delay": "Usual delay (days)", "reliability": "Score",
                                        "grade": "Grade"}),
                 hide_index=True, **WIDE,
                 column_config={"Open €": st.column_config.NumberColumn(format="€%.0f"),
                                "Overdue €": st.column_config.NumberColumn(format="€%.0f"),
                                "Usual delay (days)": st.column_config.NumberColumn(format="%.0f")})

# ---------------------------------------------------------------- 3. Payment protection
with tab3:
    flagged = scored[scored.decision != "PAY"]
    st.markdown(f"#### {len(flagged)} of {len(scored)} queued payments need attention · "
                f"{eur(flagged.amount.sum())} protected")
    icon = {"HOLD": "🛑", "REVIEW": "⚠️", "PAY": "✅"}
    for r in scored.sort_values("risk_score", ascending=False).itertuples():
        title = f"{icon[r.decision]} {r.decision} · {r.supplier} · {eur(r.amount)} · risk {r.risk_score}/100"
        with st.expander(title, expanded=r.decision == "HOLD"):
            st.caption(f"Invoice {r.supplier_invoice_no} · IBAN {r.iban} · requested via {r.channel}")
            if r.reasons:
                for reason in r.reasons:
                    st.markdown(f"- {reason}")
            else:
                st.markdown("No warning signs. Normal payment.")

# ---------------------------------------------------------------- 4. Ask the copilot
with tab4:
    import config
    from copilot import Engine, ask

    st.markdown("#### Ask about your cash, customers and payments")
    st.caption("The numbers come from the forecast and checks above; the AI only explains them.")
    if not config.get("ANTHROPIC_API_KEY"):
        st.warning("Add ANTHROPIC_API_KEY to the .env file to use the copilot.")
    else:
        if "chat" not in st.session_state:
            st.session_state.chat, st.session_state.history = [], []
        examples = ["Can I pay salaries on the 28th?", "Who should I chase today?",
                    "Which payments should I not make, and why?", "What happens if I pay everything?"]
        cols = st.columns(len(examples))
        clicked = next((q for c, q in zip(cols, examples) if c.button(q, **WIDE)), None)
        typed = st.chat_input("Ask a question…")
        question = typed or clicked

        for role, text in st.session_state.chat:
            st.chat_message(role).markdown(text)

        if question:
            st.chat_message("user").markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Checking your numbers…"):
                    try:
                        answer, st.session_state.history, used = ask(
                            question, st.session_state.history, Engine(tables))
                    except Exception as e:          # show the problem instead of crashing the app
                        answer, used = f"Sorry, the AI service failed: {e}", []
                st.markdown(answer)
                if used:
                    st.caption("Checked: " + ", ".join(sorted(set(used))).replace("_", " "))
            st.session_state.chat += [("user", question), ("assistant", answer)]

# ---------------------------------------------------------------- 5. Connected data
with tab5:
    st.markdown("#### Where the copilot gets its data")
    st.dataframe(pd.DataFrame([
        {"Source": "Bank of Cyprus (open banking)", "Data": "Accounts, balance, transactions",
         "Status": "Sandbox: in progress · demo data shown"},
        {"Source": "Jinius", "Data": "Sales & supplier invoices, supplier payments",
         "Status": "Integration environment: test companies registered"},
        {"Source": "Company register (data.gov.cy)", "Data": "Is the supplier a real, active company?",
         "Status": "Sample file"},
    ]), hide_index=True, **WIDE)
    st.caption(f"Bank transactions loaded: {len(tables['bank_transactions']):,} · "
               f"invoices: {len(tables['sales_invoices']) + len(tables['purchase_invoices']):,} · "
               f"balance today {eur(current_balance(tables))}")
