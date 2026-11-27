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
from dashboard import month_options, period_view         # noqa: E402
from forecast import build_forecast                      # noqa: E402
from fraud_log import build_log                           # noqa: E402
from fraud import held_invoice_numbers, score_payments   # noqa: E402
from loader import TODAY, current_balance, load_tables   # noqa: E402
from receivables import late_payer_list, payer_scores    # noqa: E402
import supplier_check as sc                               # noqa: E402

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
    lang = st.radio("Language / Γλώσσα", ["English", "Ελληνικά"], horizontal=True)
    LANG = "Greek" if lang == "Ελληνικά" else "English"
    apply_holds = st.toggle("Hold suspicious payments", value=True,
                            help="Payments the fraud check flags are kept out of the forecast")
    st.caption("Data: demo (fictional business)")

held = held_invoice_numbers(scored) if apply_holds else set()
res = build_forecast(tables, held_invoice_nos=held)
s = res.summary

TABS = {"English": ["📈 Overview", "⏰ Late payers", "🛡️ Payment protection", "💬 Ask the copilot",
                    "🔌 Connected data"],
        "Greek": ["📈 Επισκόπηση", "⏰ Καθυστερήσεις πληρωμών", "🛡️ Προστασία πληρωμών", "💬 Ρωτήστε τον βοηθό",
                  "🔌 Συνδεδεμένα δεδομένα"]}
tab1, tab2, tab3, tab4, tab5 = st.tabs(TABS[LANG])

# ---------------------------------------------------------------- 1. Overview
with tab1:
    # ---- period filter
    months = month_options(tables, res)
    labels = [f"{m:%b %Y}" for m in months]
    cur = labels.index(f"{TODAY:%b %Y}")
    top_l, top_r = st.columns([3, 2])
    top_l.markdown(f"### Kyriakou Dairy · cash at a glance")
    rng = top_r.select_slider("Period", options=labels, value=(labels[cur - 1], labels[cur]),
                              label_visibility="collapsed")
    start, end = months[labels.index(rng[0])], months[labels.index(rng[1])]
    v = period_view(tables, res, scored, start, end)
    k = v["kpi"]
    note = " (incl. forecast)" if k["has_forecast"] else ""

    if s["first_negative_date"]:
        st.error(f"**Heads-up:** your balance is forecast to go negative on "
                 f"**{s['first_negative_date']:%A %d %B}** ({eur(s['lowest_balance'])} at the lowest point, "
                 f"{s['lowest_date']:%d %B}). See *Fix my cash gap* below.")
    else:
        st.success("Your balance stays positive for the next 60 days.")

    # ---- upper half: summary cards
    def card(col, label, value, sub=""):
        with col.container(border=True):
            st.caption(label)
            st.markdown(f"<div style='font-size:1.55rem;font-weight:600;color:{DARK}'>{value}</div>"
                        f"<div style='font-size:0.8rem;color:#7A8594'>{sub}&nbsp;</div>", unsafe_allow_html=True)

    r1 = st.columns(4)
    card(r1[0], "Balance today", eur(s["start_balance"]), f"{TODAY:%d %b %Y}")
    card(r1[1], f"Money in · {rng[0]}–{rng[1]}", eur(k["money_in"]), note.strip(" ()"))
    card(r1[2], f"Money out · {rng[0]}–{rng[1]}", eur(k["money_out"]), note.strip(" ()"))
    card(r1[3], "Net for the period", eur(k["net"]), "in minus out")
    r2 = st.columns(4)
    card(r2[0], "🛑 Payments on hold", eur(k["on_hold_amount"]), f"{k['on_hold_count']} payments, fraud check")
    card(r2[1], "⏰ Overdue from customers", eur(k["overdue_from_customers"]), "see Late payers")
    card(r2[2], "📤 Due in the next 7 days", eur(k["due_next_7"]), "suppliers, salaries, bills")
    card(r2[3], "📥 Expected in the next 7 days", eur(k["expected_next_7"]), "customer payments")

    # ---- charts
    g1, g2 = st.columns([3, 2])
    with g1.container(border=True):
        st.markdown("**Bank balance: actual and forecast**")
        bal = v["balance"]
        fig = go.Figure()
        for kind, style in (("Actual", dict(color=DARK, width=3)),
                            ("Forecast", dict(color=DARK, width=3, dash="dot"))):
            part = bal[bal.kind == kind]
            if len(part):
                fig.add_scatter(x=part.date, y=part.balance, name=kind, mode="lines", line=style)
        fig.add_hline(y=0, line_color="#B0B7C3", line_dash="dot")
        fig.update_layout(plot_bgcolor=SOFT, paper_bgcolor="white", height=330, yaxis_title="EUR",
                          margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, **WIDE)
    with g2.container(border=True):
        st.markdown("**Money in and out by month**")
        mo = v["monthly"]
        fig3 = go.Figure()
        fig3.add_bar(x=mo.month + " " + mo.kind.str[0].replace({"A": "", "F": "(f)"}), y=mo.money_in,
                     name="In", marker_color=BLUE)
        fig3.add_bar(x=mo.month + " " + mo.kind.str[0].replace({"A": "", "F": "(f)"}), y=-mo.money_out,
                     name="Out", marker_color=GREY)
        fig3.update_layout(barmode="group", plot_bgcolor=SOFT, paper_bgcolor="white", height=330,
                           margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig3, **WIDE)
        st.caption("(f) = forecast")

    # ---- detail sections
    money = st.column_config.NumberColumn(format="€%.0f")
    t_hold, t_due, t_exp, t_out, t_in = st.tabs(
        [f"🛑 On hold ({len(v['on_hold'])})", f"📤 Payments due ({len(v['payments_due'])})",
         f"📥 Expected payments ({len(v['expected_in'])})", f"⬆️ Outgoing transactions ({len(v['outgoing'])})",
         f"⬇️ Incoming transactions ({len(v['incoming'])})"])
    with t_hold:
        h = v["on_hold"].assign(reason=v["on_hold"].reasons.map(lambda r: r[0].split(" (+")[0] if r else ""))
        st.dataframe(h[["payment_id", "supplier", "amount", "decision", "risk_score", "reason"]].rename(
            columns={"payment_id": "Payment", "supplier": "Supplier", "amount": "Amount", "decision": "Decision",
                     "risk_score": "Risk", "reason": "Main reason"}),
            hide_index=True, **WIDE, column_config={"Amount": money})
    for tab_, key, empty in ((t_due, "payments_due", "No future dates in this period."),
                             (t_exp, "expected_in", "No future dates in this period.")):
        with tab_:
            df = v[key]
            if df.empty:
                st.caption(empty)
            else:
                st.dataframe(df[["date", "party", "detail", "source", "amount"]].assign(amount=df.amount.abs())
                             .rename(columns={"date": "Date", "party": "Who", "detail": "Reference",
                                              "source": "Basis", "amount": "Amount"}),
                             hide_index=True, **WIDE, column_config={
                                 "Amount": money, "Date": st.column_config.DateColumn(format="DD MMM YYYY")})
    for tab_, key in ((t_out, "outgoing"), (t_in, "incoming")):
        with tab_:
            df = v[key]
            if df.empty:
                st.caption("No past transactions in this period (it is in the future).")
            else:
                st.dataframe(df[["date", "counterparty", "category", "reference", "amount"]]
                             .assign(amount=df.amount.abs()).sort_values("date", ascending=False)
                             .rename(columns={"date": "Date", "counterparty": "Who", "category": "Category",
                                              "reference": "Reference", "amount": "Amount"}),
                             hide_index=True, **WIDE, column_config={
                                 "Amount": money, "Date": st.column_config.DateColumn(format="DD MMM YYYY")})

    if s["first_negative_date"] and apply_holds:
        plan = build_gap_plan(res, tables)
        p = plan.summary
        st.divider()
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
    import config
    from copilot import draft_reminder
    for r in late.itertuples():
        box = st.error if r.abnormal else st.warning
        box(f"**{r.name}** · {eur(r.overdue_amount)} overdue, up to {r.max_days_overdue} days "
            f"(usually {r.usual_delay:.0f} days late) · grade **{r.grade}** · reminder: **{r.reminder_tone}**")
        key = f"rem_{r.customer_id}_{LANG}"
        if config.get("ANTHROPIC_API_KEY") and st.button(f"✉️ Draft reminder ({lang})", key=f"btn_{key}"):
            with st.spinner("Drafting…"):
                try:
                    st.session_state[key] = draft_reminder(r._asdict(), LANG)
                except Exception as e:
                    st.session_state[key] = f"Could not draft: {e}"
        if key in st.session_state:
            st.text_area("Ready to send (edit if needed)", st.session_state[key], height=200, key=f"ta_{key}")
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
    checks = {k[4:]: v for k, v in st.session_state.items() if str(k).startswith("chk_")}
    log = build_log(tables, scored, checks)

    st.markdown("### 🛡️ Risk & fraud log")
    f1, f2, f3, f4 = st.columns([2, 2, 2, 2])
    d_from = f1.date_input("From", log.logged_on.min().date(), format="DD/MM/YYYY")
    d_to = f2.date_input("To", TODAY.date(), format="DD/MM/YYYY")
    dec = f3.multiselect("Decision", sorted(log.decision.unique()), placeholder="All decisions")
    typ = f4.multiselect("Type", sorted(log.type.unique()), placeholder="Supplier & customer")
    view = log[(log.logged_on.dt.date >= d_from) & (log.logged_on.dt.date <= d_to)]
    if dec:
        view = view[view.decision.isin(dec)]
    if typ:
        view = view[view.type.isin(typ)]

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Alerts in period", len(view))
    k2.metric("Open now", int((view.status == "Open").sum()))
    k3.metric("Money protected", eur(view[view.decision.isin(["HOLD", "REVIEW"])].amount.sum()))
    k4.metric("Blocked as fraud", int(view.action_taken.str.contains("Blocked|FAILED").sum()))

    st.dataframe(view.rename(columns={
        "logged_on": "Logged on", "type": "Type", "party": "Supplier / customer", "reference": "Reference",
        "amount": "Amount", "risk_score": "Risk", "decision": "Decision", "reason": "Reason",
        "action_taken": "Action taken", "status": "Status"}),
        hide_index=True, **WIDE, column_config={
            "Logged on": st.column_config.DateColumn(format="DD MMM YYYY"),
            "Amount": st.column_config.NumberColumn(format="€%.0f"),
            "Risk": st.column_config.NumberColumn(format="%d"),
            "Reason": st.column_config.TextColumn(width="medium"),
            "Action taken": st.column_config.TextColumn(width="large")})

    st.divider()
    flagged = scored[scored.decision != "PAY"]
    st.markdown(f"#### Today's payment queue: {len(flagged)} of {len(scored)} need attention · "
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
            if sc.eligible(tables, r):
                ch = sc.build_challenge(tables, r)
                st.markdown("**🔐 Verify with the supplier (known-facts check)**")
                st.caption(f"Sent via: {ch.contact}. Never by replying to the email that asked for the change.")
                st.info(ch.message)
                c1, c2, c3 = st.columns(3)
                outcome = None
                if c1.button("Genuine supplier replies", key=f"g_{r.payment_id}"):
                    outcome = sc.verify(ch, *sc.simulated_answer(ch, True))
                if c2.button("Fraudster replies", key=f"f_{r.payment_id}"):
                    outcome = sc.verify(ch, *sc.simulated_answer(ch, False))
                if c3.button("No reply in 24 h", key=f"n_{r.payment_id}"):
                    outcome = sc.verify(ch, [], None)
                if outcome:
                    st.session_state[f"chk_{r.payment_id}"] = (outcome, sc.apply(r, outcome))
                    st.rerun()                       # refresh the log table above
                if f"chk_{r.payment_id}" in st.session_state:
                    out, res2 = st.session_state[f"chk_{r.payment_id}"]
                    show = st.error if res2["new_decision"] == "HOLD" else st.warning \
                        if res2["new_decision"] == "REVIEW" else st.success
                    show(f"**{out['result'].replace('_', ' ').upper()}**: {out['explain']}  \n"
                         f"Risk {r.risk_score} → **{res2['new_score']}** · decision **{res2['new_decision']}**. "
                         f"{res2['note']}")
            elif r.decision != "PAY":
                st.caption("New supplier with no shared payment history: verify by phone and company register.")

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
        examples = {"English": ["Can I pay salaries on the 28th?", "Who should I chase today?",
                                "Which payments should I not make, and why?", "How do I fix my cash gap?"],
                    "Greek": ["Μπορώ να πληρώσω μισθούς στις 28;", "Ποιον πρέπει να κυνηγήσω σήμερα;",
                              "Ποιες πληρωμές να μην κάνω και γιατί;", "Πώς καλύπτω το ταμειακό κενό;"]}[LANG]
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
                            question, st.session_state.history, Engine(tables), language=LANG)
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
