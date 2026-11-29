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
st.set_page_config(page_title="Kalimera · cash and payment safety", page_icon="☕", layout="wide")
LOGO = (Path(__file__).resolve().parent / "assets" / "kalimera_logo.svg").read_text()

# ---------------------------------------------------------------- look and feel
st.markdown("""
<style>
#MainMenu, footer, [data-testid="stDecoration"], .stAppDeployButton {display: none !important;}
header[data-testid="stHeader"] {background: transparent;}
.block-container {padding-top: 1.2rem; max-width: 1280px;}
.k-hero {display:flex; align-items:center; justify-content:space-between; gap:1.5rem;
         background:#EEF3F8; border:1px solid #DCE6F0; border-radius:18px; padding:1rem 1.6rem; margin-bottom:0.8rem;}
.k-brand {display:flex; align-items:center; gap:1.1rem;}
.k-brand svg {width:64px; height:66px;}
.k-name {font-size:2.3rem; font-weight:700; color:#1F3A5A; line-height:1;}
.k-tag {font-size:1.02rem; color:#3F6E9A; margin-top:0.35rem;}
.k-desc {font-size:0.86rem; color:#6B7787; margin-top:0.15rem;}
.k-side {text-align:right; font-size:0.85rem; color:#6B7787; line-height:1.6;}
.k-pill {display:inline-block; background:white; border:1px solid #DCE6F0; border-radius:999px;
         padding:0.1rem 0.7rem; color:#1F3A5A; font-weight:600; margin-left:0.3rem;}
.stTabs [data-baseweb="tab-list"] {gap:0.4rem;}
.stTabs [data-baseweb="tab"] {font-size:1rem; padding:0.4rem 0.9rem; border-radius:10px 10px 0 0;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:16px !important; border-color:#E1E7EE !important;
         box-shadow:0 4px 14px rgba(31,58,90,0.06);}
.k-hello {font-size:1.6rem; font-weight:600; color:#1F3A5A; margin:0.4rem 0 0.1rem 0;}
.k-sub {color:#6B7787; margin-bottom:0.8rem;}
.k-kick {font-size:0.8rem; letter-spacing:0.08em; color:#6B7787; font-weight:600;}
.k-big {font-size:1.9rem; font-weight:700; color:#1F3A5A; line-height:1.15; margin:0.35rem 0;}
.k-big.warn {color:#A9532A;}
.k-line {color:#4A5566; font-size:0.95rem; min-height:2.8rem;}
.k-done {background:#EEF6F1; border:1px solid #CFE6D8; color:#24613F; border-radius:12px; padding:0.7rem 0.9rem;
         font-size:0.92rem; margin-top:0.6rem;}
[data-testid="stSidebar"] {background:#F5F8FB;}
</style>""", unsafe_allow_html=True)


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
    st.markdown("### ☕ Kalimera")
    st.caption("Cash-flow planning and payment protection for small businesses · by Bank of Cyprus, inside Jinius")
    st.markdown("**Kyriakou Dairy Ltd**  \nHalloumi producer, Limassol")
    st.caption(f"Demo date: {TODAY:%d %B %Y}")
    st.divider()
    lang = st.radio("Language / Γλώσσα", ["English", "Ελληνικά"], horizontal=True)
    LANG = "Greek" if lang == "Ελληνικά" else "English"
    apply_holds = st.toggle("Hold suspicious payments", value=True,
                            help="Payments the fraud check flags are kept out of the forecast")
    st.caption("Data: demo (fictional business)")

confirmed = {k[3:] for k in st.session_state if str(k).startswith("ok_")}
confirmed_inv = set(scored.loc[scored.payment_id.isin(confirmed), "supplier_invoice_no"])
held = (held_invoice_numbers(scored) - confirmed_inv) if apply_holds else set()
res = build_forecast(tables, held_invoice_nos=held)
s = res.summary

st.markdown(f"""<div class="k-hero"><div class="k-brand">{LOGO}<div>
<div class="k-name">Kalimera</div>
<div class="k-tag">Your business, checked before your first coffee.</div>
<div class="k-desc">Cash-flow planning and payment protection for small businesses</div></div></div>
<div class="k-side">by <b>Bank of Cyprus</b> · inside <b>Jinius</b><br>
<span class="k-pill">Kyriakou Dairy Ltd</span><span class="k-pill">{TODAY:%d %b %Y}</span></div></div>""",
            unsafe_allow_html=True)

TABS = {"English": ["☕ Today", "📈 Overview", "🔮 What-if planner", "⏰ Late payers", "🛡️ Payment protection",
                    "🔌 Connected data"],
        "Greek": ["☕ Σήμερα", "📈 Επισκόπηση", "🔮 Σενάρια «τι θα γινόταν αν»", "⏰ Καθυστερήσεις πληρωμών",
                  "🛡️ Προστασία πληρωμών", "🔌 Συνδεδεμένα δεδομένα"]}
tab_today, tab1, tab_w, tab2, tab3, tab5 = st.tabs(TABS[LANG])

# ---------------------------------------------------------------- 0. Today: three answers, three clicks
with tab_today:
    hello, sub = {"English": ("Kalimera, Andreas ☕", "Three things need you today, before your coffee gets cold."),
                  "Greek": ("Καλημέρα, Ανδρέα ☕", "Τρία πράγματα σας χρειάζονται σήμερα, πριν κρυώσει ο καφές σας.")}[LANG]
    st.markdown(f"<div class='k-hello'>{hello}</div><div class='k-sub'>{sub}</div>", unsafe_allow_html=True)
    c_cash, c_safe, c_owed = st.columns(3, gap="medium")

    def spark(daily, color, after=None):
        f = go.Figure()
        f.add_scatter(x=daily.date, y=daily.balance, mode="lines", line=dict(color=color, width=2.5,
                      dash="dot" if after is not None else "solid"), name="Today's path")
        if after is not None:
            f.add_scatter(x=after.date, y=after.balance, mode="lines", line=dict(color="#3F6E9A", width=3),
                          name="With BoC financing")
        f.add_hline(y=0, line_color="#C9CED6", line_dash="dot")
        f.update_layout(height=150, margin=dict(l=0, r=0, t=4, b=0), showlegend=False,
                        plot_bgcolor="white", paper_bgcolor="white",
                        xaxis=dict(showgrid=False, tickformat="%d %b"), yaxis=dict(showgrid=False, visible=False))
        return f

    # ---- 1. cash
    with c_cash.container(border=True, key="card_cash"):
        st.markdown("<div class='k-kick'>💶 CASH</div>", unsafe_allow_html=True)
        if s["first_negative_date"]:
            plan = build_gap_plan(res, tables)
            p = plan.summary
            st.markdown(f"<div class='k-big warn'>You run short on {s['first_negative_date']:%d %B}</div>"
                        f"<div class='k-line'>Lowest point {eur(s['lowest_balance'])} on "
                        f"{s['lowest_date']:%d %B}, unless you act now.</div>", unsafe_allow_html=True)
            fixed = st.session_state.get("today_fix", False)
            st.plotly_chart(spark(plan.daily_before, "#A9532A" if not fixed else "#9AA5B1",
                                  plan.daily_after if fixed else None),
                            config={"displayModeBar": False}, key="spark_cash", **WIDE)
            if not fixed:
                if st.button("Fix it", type="primary", key="btn_fix", **WIDE):
                    st.session_state.today_fix = True
                    st.rerun()
            else:
                st.markdown(f"<div class='k-done'>✅ <b>Gap closed.</b> Bank of Cyprus advances "
                            f"{eur(p['advance_total'])} on {p['invoices_financed']} Jinius invoices"
                            f"{' + ' + eur(p['overdraft_needed']) + ' overdraft' if p['overdraft_needed'] else ''}"
                            f" · fee {eur(p['fee_total'])}. Repaid automatically when customers pay.</div>",
                            unsafe_allow_html=True)
        else:
            st.markdown("<div class='k-big'>Cash is fine for 60 days</div>"
                        "<div class='k-line'>Your balance stays positive.</div>", unsafe_allow_html=True)

    # ---- 2. payment safety
    with c_safe.container(border=True, key="card_safe"):
        st.markdown("<div class='k-kick'>🛡️ PAYMENT SAFETY</div>", unsafe_allow_html=True)
        risky = scored[(scored.decision == "HOLD") & ~scored.payment_id.isin(confirmed)] \
            .sort_values("risk_score", ascending=False)
        if len(risky):
            r0 = risky.iloc[0]
            n = len(risky)
            why = r0.reasons[0] if len(r0.reasons) else "Unusual payment"
            st.markdown(f"<div class='k-big warn'>{n} payment{'s' if n > 1 else ''} look{'' if n > 1 else 's'} "
                        f"like a scam</div><div class='k-line'><b>{eur(r0.amount)} to {r0.supplier}</b><br>"
                        f"{why}</div>", unsafe_allow_html=True)
            st.markdown(f"<div style='font-size:3.2rem;text-align:center;margin:0.6rem 0'>🛑</div>"
                        f"<div style='text-align:center;color:#6B7787;font-size:0.9rem;margin-bottom:0.8rem'>"
                        f"Risk {int(r0.risk_score)}/100 · {eur(risky.amount.sum())} at stake</div>",
                        unsafe_allow_html=True)
            if not st.session_state.get("today_hold"):
                if st.button("Hold it", type="primary", key="btn_hold", **WIDE):
                    st.session_state.today_hold = True
                    st.rerun()
            else:
                st.markdown(f"<div class='k-done'>✅ <b>Held.</b> {eur(risky.amount.sum())} protected. "
                            f"We asked {r0.supplier} to confirm the bank details by phone, using the number "
                            f"on file, not the one in the email.</div>", unsafe_allow_html=True)
        else:
            st.markdown("<div class='k-big'>All payments look safe</div>", unsafe_allow_html=True)

    # ---- 3. money owed
    with c_owed.container(border=True, key="card_owed"):
        st.markdown("<div class='k-kick'>⏰ MONEY OWED TO YOU</div>", unsafe_allow_html=True)
        late_t = late_payer_list(tables)
        if len(late_t):
            lp = late_t.sort_values("overdue_amount", ascending=False).iloc[0]
            st.markdown(f"<div class='k-big'>{lp['name']} owes you {eur(lp['overdue_amount'])}</div>"
                        f"<div class='k-line'>{int(lp['max_days_overdue'])} days late · usually "
                        f"{lp['usual_delay']:.0f} days · {len(late_t)} customers to chase in total</div>",
                        unsafe_allow_html=True)
            st.markdown(f"<div style='font-size:3.2rem;text-align:center;margin:0.6rem 0'>✉️</div>"
                        f"<div style='text-align:center;color:#6B7787;font-size:0.9rem;margin-bottom:0.8rem'>"
                        f"Reminder tone: {lp['reminder_tone']}</div>", unsafe_allow_html=True)
            rkey = f"today_rem_{LANG}"
            if rkey not in st.session_state:
                if st.button("Send reminder", type="primary", key="btn_rem", **WIDE):
                    import config
                    from copilot import draft_reminder
                    with st.spinner("Writing the reminder…"):
                        try:
                            st.session_state[rkey] = draft_reminder(lp.to_dict(), LANG) \
                                if config.get("ANTHROPIC_API_KEY") else None
                        except Exception:
                            st.session_state[rkey] = None
                        if not st.session_state[rkey]:
                            st.session_state[rkey] = (f"Dear {lp['name']},\n\nA friendly reminder that "
                                                      f"{eur(lp['overdue_amount'])} is now overdue. Could you "
                                                      f"let us know when we can expect payment?\n\n"
                                                      f"Kind regards,\nAndreas, Kyriakou Dairy")
                    st.rerun()
            else:
                st.markdown("<div class='k-done'>✅ <b>Reminder ready.</b> Edit it and send.</div>",
                            unsafe_allow_html=True)
                st.text_area("Reminder", st.session_state[rkey], height=170, label_visibility="collapsed",
                             key="today_rem_text")
        else:
            st.markdown("<div class='k-big'>Nobody is late</div>", unsafe_allow_html=True)

    if any(st.session_state.get(k) for k in ("today_fix", "today_hold")):
        if st.button("↺ Reset demo", key="btn_reset_today"):
            for k in ("today_fix", "today_hold", "today_rem_English", "today_rem_Greek"):
                st.session_state.pop(k, None)
            st.rerun()
    st.caption("Numbers are computed by the forecast and payment checks; the AI only writes the words. "
               "Details are in the other tabs.")

# ---------------------------------------------------------------- 1. Overview
with tab1:
    # ---- period filter
    months = month_options(tables, res)
    labels = [m.strftime("%b %Y") for m in months]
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

# ---------------------------------------------------------------- What-if planner
with tab_w:
    import datetime as _dt

    from whatif import PRESETS, apply_whatif, verdict
    from whatif import _summary as wi_summary

    st.markdown("### 🔮 What-if planner")
    st.caption("Test a decision before you make it. Same forecast, new assumptions: the numbers are computed, "
               "not guessed.")
    ev0 = res.events
    customers = list(ev0[ev0.amount > 0].groupby("party").amount.sum().sort_values(ascending=False).index)
    suppliers = list(ev0[ev0.source.isin(["open purchase invoice", "projected purchases"])]
                     .groupby("party").amount.sum().sort_values().index)
    d_first, d_last = res.daily.date.min().date(), res.daily.date.max().date()

    WI_DEFAULTS = {"wi_delay_cust": [], "wi_delay_days": 30, "wi_lost": [], "wi_collect": False,
                   "wi_collect_date": _dt.date(2026, 6, 10), "wi_sales": 0, "wi_cost": 0,
                   "wi_cost_start": _dt.date(2026, 7, 1), "wi_oneoff": 0, "wi_oneoff_date": _dt.date(2026, 6, 15),
                   "wi_sup": [], "wi_sup_days": 14}
    for k, v in WI_DEFAULTS.items():
        st.session_state.setdefault(k, v)

    def _load_preset():
        name = st.session_state.wi_preset
        for k, v in WI_DEFAULTS.items():
            st.session_state[k] = v
        lev = PRESETS.get(name, {})
        if "customer_delay" in lev:
            (c, n), = lev["customer_delay"].items()
            st.session_state.wi_delay_cust, st.session_state.wi_delay_days = [c], n
        if "customer_lost" in lev:
            st.session_state.wi_lost = lev["customer_lost"]
        if "collect_at_risk" in lev:
            st.session_state.wi_collect = True
            st.session_state.wi_collect_date = pd.Timestamp(lev["collect_at_risk"]).date()
        if "sales_change_pct" in lev:
            st.session_state.wi_sales = lev["sales_change_pct"]
        if "new_monthly_cost" in lev:
            st.session_state.wi_cost = lev["new_monthly_cost"][0]
            st.session_state.wi_cost_start = pd.Timestamp(lev["new_monthly_cost"][1]).date()
        if "one_off" in lev:
            st.session_state.wi_oneoff = lev["one_off"][0]
            st.session_state.wi_oneoff_date = pd.Timestamp(lev["one_off"][1]).date()
        if "supplier_delay" in lev:
            (sp, n), = lev["supplier_delay"].items()
            st.session_state.wi_sup, st.session_state.wi_sup_days = [sp], n

    st.selectbox("Start from an example", ["(build your own)"] + list(PRESETS), key="wi_preset")
    if st.session_state.get("wi_preset_applied") != st.session_state.wi_preset:
        _load_preset()                       # set the controls below before they are drawn
        st.session_state.wi_preset_applied = st.session_state.wi_preset

    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown("**Your customers**")
        st.multiselect("These customers pay later…", customers, key="wi_delay_cust")
        st.slider("…by how many days", 5, 60, step=5, key="wi_delay_days")
        st.multiselect("These customers stop paying", customers, key="wi_lost")
        c1, c2 = st.columns([1, 1])
        c1.checkbox("Coral Bay pays its overdue on…", key="wi_collect")
        c2.date_input("date", min_value=d_first, max_value=d_last, key="wi_collect_date",
                      label_visibility="collapsed", format="DD/MM/YYYY")
    with right.container(border=True):
        st.markdown("**Your decisions**")
        st.slider("Future sales change (%)", -50, 50, step=5, key="wi_sales",
                  help="Milk, packaging and ingredients move by the same %.")
        c1, c2 = st.columns(2)
        c1.number_input("New monthly cost €", 0, 50_000, step=100, key="wi_cost",
                        help="e.g. seasonal staff, paid on the 28th")
        c2.date_input("starting", min_value=d_first, max_value=d_last, key="wi_cost_start", format="DD/MM/YYYY")
        c1, c2 = st.columns(2)
        c1.number_input("One-off purchase €", 0, 200_000, step=500, key="wi_oneoff")
        c2.date_input("on", min_value=d_first, max_value=d_last, key="wi_oneoff_date", format="DD/MM/YYYY")
        c1, c2 = st.columns(2)
        c1.multiselect("Pay these suppliers later", suppliers, key="wi_sup")
        c2.slider("by days", 5, 30, step=1, key="wi_sup_days")

    ss = st.session_state
    levers = {"customer_delay": {c: ss.wi_delay_days for c in ss.wi_delay_cust},
              "customer_lost": ss.wi_lost,
              "collect_at_risk": str(ss.wi_collect_date) if ss.wi_collect else None,
              "sales_change_pct": ss.wi_sales,
              "new_monthly_cost": (ss.wi_cost, str(ss.wi_cost_start)) if ss.wi_cost else None,
              "one_off": (ss.wi_oneoff, str(ss.wi_oneoff_date)) if ss.wi_oneoff else None,
              "supplier_delay": {sp: ss.wi_sup_days for sp in ss.wi_sup}}
    w = apply_whatif(res, levers)
    base, new = wi_summary(res.daily, s["start_balance"]), w.summary

    if not w.changes:
        st.info("Pick an example or change a setting above to see its effect.")
    else:
        text = verdict(base, new)
        (st.success if new["lowest_balance"] >= base["lowest_balance"] else st.error)(text)
        m1, m2, m3 = st.columns(3)
        m1.metric("First day below zero", new["first_negative_date"].strftime("%d %b")
                  if new["first_negative_date"] else "none",
                  (base["first_negative_date"].strftime("was %d %b") if base["first_negative_date"] else "was none"),
                  delta_color="off")
        m2.metric("Lowest balance", eur(new["lowest_balance"]),
                  f"{new['lowest_balance'] - base['lowest_balance']:+,.0f} €")
        m3.metric("Days below zero", new["days_negative"], new["days_negative"] - base["days_negative"],
                  delta_color="inverse")
        figw = go.Figure()
        figw.add_scatter(x=res.daily.date, y=res.daily.balance, name="Today's forecast",
                         line=dict(color="#9AA5B1", width=2, dash="dot"))
        figw.add_scatter(x=w.daily.date, y=w.daily.balance, name="What-if", line=dict(color=DARK, width=3))
        figw.add_hline(y=0, line_color="#B0B7C3", line_dash="dot")
        figw.update_layout(plot_bgcolor=SOFT, paper_bgcolor="white", height=360, yaxis_title="EUR",
                           margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(figw, **WIDE)
        st.markdown("**What changed**")
        for c in w.changes:
            st.markdown(f"- {c}")
        st.caption("Ask the copilot too, e.g. *\"What if Metro pays 30 days later?\"*")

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
    log = build_log(tables, scored, checks, confirmed=confirmed)

    st.markdown("### 🛡️ Payment safety log")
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

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Alerts in period", len(view))
    k2.metric("Open now", int((view.status == "Open").sum()))
    k3.metric("Money protected", eur(view[view.decision.isin(["HOLD", "REVIEW"])].amount.sum()))
    k4.metric("Blocked as fraud", int(view.action_taken.str.contains("Blocked|FAILED").sum()))
    k5.metric("False alarms", int(view.action_taken.str.contains("Paid").sum()),
              help="Alerts that turned out to be genuine after a check. Kept low so normal business is not slowed.")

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
        if r.payment_id in confirmed:
            title = f"✅ PAY · {r.supplier} · {eur(r.amount)} · confirmed genuine by owner"
        with st.expander(title, expanded=r.decision == "HOLD" and r.payment_id not in confirmed):
            st.caption(f"Invoice {r.supplier_invoice_no} · IBAN {r.iban} · requested via {r.channel} · "
                       f"{r.trust_status}")
            if r.reasons:
                for reason in r.reasons:
                    st.markdown(f"- 🔺 {reason}")
            else:
                st.markdown("No warning signs. Normal payment.")
            for t in r.trust:
                st.markdown(f"- ✅ {t}")
            if r.trust_offset:
                st.caption(f"Trust signals offset {r.trust_offset} points of 'new supplier' risk.")
            if r.decision != "PAY" and r.payment_id not in confirmed:
                if st.button("Mark as genuine (false alarm)", key=f"okbtn_{r.payment_id}",
                             help="Use after you have verified it yourself, e.g. by phone."):
                    st.session_state[f"ok_{r.payment_id}"] = True
                    st.rerun()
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

    # ---- New supplier check
    st.divider()
    st.markdown("#### 🆕 New supplier check")
    st.caption("New suppliers are normal. We check them against independent sources the fraudster does not "
               "control, so a genuine one passes automatically, even if it is not on Jinius and banks elsewhere.")
    from trust import PRESETS, check_new_supplier
    preset = st.selectbox("Example", list(PRESETS), key="ns_preset")
    pv = PRESETS[preset]
    with st.form("new_supplier"):
        a1, a2, a3 = st.columns([3, 2, 3])
        n_name = a1.text_input("Company name", pv["name"])
        n_vat = a2.text_input("VAT number", pv["vat"])
        n_iban = a3.text_input("IBAN", pv["iban"])
        b1, b2, b3 = st.columns([2, 2, 3])
        n_country = b1.selectbox("Company country", ["CY", "GR", "IT", "DE", "LT"],
                                 index=["CY", "GR", "IT", "DE", "LT"].index(pv["country"]))
        n_amount = b2.number_input("First payment €", value=float(pv["amount"]), step=100.0)
        n_urgent = b3.checkbox("Supplier is pressing to be paid urgently", pv["urgent"])
        go_check = st.form_submit_button("Run checks", type="primary")
    ns = check_new_supplier(n_name, n_vat, n_iban, n_country, n_amount, n_urgent, TODAY)
    st.dataframe(ns["checks"], hide_index=True, **WIDE)
    show = {"PAY": st.success, "REVIEW": st.warning, "HOLD": st.error}[ns["decision"]]
    show(f"**{ns['decision']}** · score {ns['score']}/100 (risk {ns['risk']}, trust −{ns['trust_offset']}). "
         f"{ns['advice']}")
    st.caption("Demo: the name-to-IBAN (Verification of Payee) and VAT (VIES) answers are simulated; the real "
               "services come from the payee's bank and the EU VIES system. Company register: sample extract.")

# ---------------------------------------------------------------- 5. Connected data
with tab5:
    import json as _json

    from adapters import boc as boc_api

    SAMPLES = boc_api.SAMPLES

    def _find_amount(obj):
        """First numeric 'amount'-like value in a BoC balance answer (shapes vary)."""
        if isinstance(obj, dict):
            for k in ("availableBalance", "balanceAmount", "amount", "balance"):
                v = obj.get(k)
                if isinstance(v, (int, float, str)):
                    try:
                        return float(v)
                    except ValueError:
                        pass
            for v in obj.values():
                r = _find_amount(v)
                if r is not None:
                    return r
        if isinstance(obj, list):
            for v in obj:
                r = _find_amount(v)
                if r is not None:
                    return r
        return None

    def _read(name):
        f = SAMPLES / name
        return _json.loads(f.read_text()) if f.exists() else None

    st.markdown("#### 🏦 Bank of Cyprus: live open banking (PSD2 sandbox)")
    session = _json.loads(boc_api.SESSION.read_text()) if boc_api.SESSION.exists() else None
    if not session:
        st.info("Not linked yet. In Terminal: `python src/adapters/boc.py use <subscriptionId>` "
                "(the subscription activated in Postman), then refresh this page.")
    else:
        c1, c2 = st.columns([3, 1])
        c1.success(f"Connected ✅ · subscription `{session['subscriptionId']}` · linked {session.get('connected_at', '')}"
                   f" · consent valid about 90 days")
        if c2.button("🔄 Refresh from Bank of Cyprus", **WIDE):
            with st.spinner("Calling Bank of Cyprus…"):
                try:
                    tok = boc_api.client_token()
                    accs = boc_api.accounts(tok, session["subscriptionId"])
                    for acc_ in accs:
                        boc_api.balance(tok, session["subscriptionId"], acc_["accountId"])
                        boc_api.statement(tok, session["subscriptionId"], acc_["accountId"])
                    st.session_state.boc_refreshed = pd.Timestamp.now().strftime("%H:%M:%S")
                except BaseException as e:          # SystemExit from the adapter too
                    st.error(f"Live call failed, showing the last saved answers instead. ({e})")

        accs = _read("accounts.json") or []
        accs = accs if isinstance(accs, list) else accs.get("accounts", [])
        if accs:
            when = st.session_state.get("boc_refreshed") or pd.Timestamp(
                (SAMPLES / "accounts.json").stat().st_mtime, unit="s").strftime("%d %b %H:%M")
            st.caption(f"Last answer from Bank of Cyprus: {when} (saved, so the demo also works offline)")
            rows = [{"Account": x.get("accountId"), "Owner": x.get("accountName"), "Type": x.get("accountType"),
                     "IBAN": x.get("IBAN"), "Currency": x.get("currency"),
                     "Balance": _find_amount(_read(f"balance_{x.get('accountId')}.json"))} for x in accs]
            st.dataframe(pd.DataFrame(rows), hide_index=True, **WIDE,
                         column_config={"Balance": st.column_config.NumberColumn(format="€%.2f")})

            pick = st.selectbox("Transactions of account", [r["Account"] for r in rows])
            stmt = _read(f"statement_{pick}.json")
            acc_rec = next(x for x in accs if x.get("accountId") == pick)
            if stmt:
                tx = boc_api.statement_to_bank_transactions(stmt, acc_rec)
                if len(tx):
                    st.dataframe(tx.sort_values("date", ascending=False), hide_index=True, **WIDE,
                                 column_config={"date": st.column_config.DateColumn("date", format="DD MMM YYYY"),
                                                "amount": st.column_config.NumberColumn(format="€%.2f")})
                    st.caption("Converted live by our BoC adapter into the same bank_transactions table the "
                               "forecast and payment checks use. Same engine, real bank data.")
                else:
                    st.caption("No transactions returned for this account and date range.")
            else:
                st.caption("No statement saved for this account yet: press Refresh.")
        else:
            st.caption("No saved answers yet: press Refresh from Bank of Cyprus.")

    st.divider()
    st.markdown("#### 🧾 Jinius: live invoices (integration environment)")
    from adapters import jinius as jin_api
    import config as _cfg
    if not (_cfg.get("JINIUS_CLIENT_ID") and _cfg.get("JINIUS_CLIENT_SECRET")):
        st.info("Add JINIUS_CLIENT_ID and JINIUS_CLIENT_SECRET (Kyriakou Dairy's Developer settings) to .env.")
    else:
        j1, j2 = st.columns([3, 1])
        if j2.button("🔄 Refresh from Jinius", **WIDE):
            with st.spinner("Calling Jinius…"):
                try:
                    tok_j = jin_api.token()
                    jin_api.invoices(tok_j, "receivable")
                    jin_api.invoices(tok_j, "payable")
                    st.session_state.jin_refreshed = pd.Timestamp.now().strftime("%H:%M:%S")
                except BaseException as e:
                    st.error(f"Live call failed, showing the last saved answers instead. ({e})")
        rec_docs, pay_docs = _read("jinius_receivable.json"), _read("jinius_payable.json")
        if rec_docs is None and pay_docs is None:
            j1.caption("No answers saved yet: press Refresh from Jinius.")
        else:
            when_j = st.session_state.get("jin_refreshed") or pd.Timestamp(
                (SAMPLES / "jinius_receivable.json").stat().st_mtime, unit="s").strftime("%d %b %H:%M")
            rec_t = jin_api.to_table(rec_docs or [], "receivable")
            pay_t = jin_api.to_table(pay_docs or [], "payable")
            overdue = rec_t[rec_t.days_overdue > 0] if len(rec_t) else rec_t
            j1.success(f"Connected ✅ · {len(rec_t)} invoices to customers, {len(pay_t)} from suppliers · "
                       f"{len(overdue)} overdue · last answer {when_j}")
            cfg_cols = {"issue_date": st.column_config.DateColumn("issued", format="DD MMM YYYY"),
                        "due_date": st.column_config.DateColumn("due", format="DD MMM YYYY"),
                        "amount": st.column_config.NumberColumn(format="€%.2f"),
                        "paid_so_far": st.column_config.NumberColumn(format="€%.2f")}
            show_cols = ["invoice_id", "party", "issue_date", "due_date", "amount", "jinius_status", "days_overdue"]
            jt1, jt2 = st.tabs([f"Customers owe us ({len(rec_t)})", f"We owe suppliers ({len(pay_t)})"])
            with jt1:
                if len(rec_t):
                    st.dataframe(rec_t[show_cols].sort_values("days_overdue", ascending=False), hide_index=True,
                                 **WIDE, column_config=cfg_cols)
                    if len(overdue):
                        worst = overdue.sort_values("days_overdue").iloc[-1]
                        st.warning(f"From live Jinius data: **{worst.party}** is {worst.days_overdue} days overdue "
                                   f"on {worst.invoice_id} ({eur(worst.amount)}). The late-payer engine uses these "
                                   "same fields.")
                else:
                    st.caption("No invoices issued yet. Seed demo invoices: `python src/adapters/jinius.py seed`")
            with jt2:
                if len(pay_t):
                    st.dataframe(pay_t[show_cols], hide_index=True, **WIDE, column_config=cfg_cols)
                else:
                    st.caption("No supplier invoices received yet.")

    st.divider()
    st.markdown("#### Where the copilot gets its data")
    st.dataframe(pd.DataFrame([
        {"Source": "Bank of Cyprus (open banking)", "Data": "Accounts, balances, transactions",
         "Status": "Live sandbox connection" if session else "Sandbox: not linked yet"},
        {"Source": "Jinius", "Data": "Sales & supplier invoices, supplier payments",
         "Status": "Live integration API (OAuth client credentials, /v3/invoices)"},
        {"Source": "Company register (data.gov.cy)", "Data": "Is the supplier a real, active company?",
         "Status": "Sample extract"},
        {"Source": "Demo business (Kyriakou Dairy, fictional)", "Data": "The story in this demo",
         "Status": "Mock data in the same 8-table format"},
    ]), hide_index=True, **WIDE)
    st.caption(f"Demo data loaded: {len(tables['bank_transactions']):,} bank transactions · "
               f"{len(tables['sales_invoices']) + len(tables['purchase_invoices']):,} invoices · "
               f"balance today {eur(current_balance(tables))}")


# ---------------------------------------------------------------- AI copilot: floating chat bubble
# A "chat with your cash" button fixed in the bottom-right corner, available on every screen.
st.markdown("""
<style>
.st-key-card_cash, .st-key-card_safe, .st-key-card_owed {min-height: 375px;}
.st-key-btn_fix, .st-key-btn_hold, .st-key-btn_rem {margin-top: auto;}
.st-key-copilot_bubble {position: fixed; bottom: 1.6rem; right: 1.8rem; z-index: 1000; width: auto !important;}
.st-key-copilot_bubble button {border-radius: 999px; padding: 0.6rem 1.2rem; background: #3F6E9A; color: white;
                               border: none; box-shadow: 0 6px 18px rgba(47,58,72,0.25); font-weight: 600;}
.st-key-copilot_bubble button:hover {background: #345C82; color: white;}
[data-testid="stPopoverBody"] {width: 470px; max-width: 92vw; max-height: 80vh; overflow-y: auto;}
.st-key-ex_0 button, .st-key-ex_1 button, .st-key-ex_2 button, .st-key-ex_3 button {
    font-size: 0.82rem; padding: 0.25rem 0.5rem; min-height: 0; border-radius: 999px;}
.st-key-ex_0 p, .st-key-ex_1 p, .st-key-ex_2 p, .st-key-ex_3 p {font-size: 0.82rem;}
</style>""", unsafe_allow_html=True)


def copilot_panel():
    import config
    from copilot import Engine, ask

    hello = {"English": "Kalimera, Andreas ☕ Ask me about your cash, customers or payments.",
             "Greek": "Καλημέρα, Ανδρέα ☕ Ρωτήστε με για τα ταμειακά, τους πελάτες ή τις πληρωμές σας."}[LANG]
    st.markdown("**☕ Ask Kalimera**")
    st.caption("Numbers come from your forecast and checks. The AI only explains them.")
    if not config.get("ANTHROPIC_API_KEY"):
        st.warning("Add ANTHROPIC_API_KEY to the .env file to use the copilot.")
        return
    if "chat" not in st.session_state:
        st.session_state.chat, st.session_state.history = [], []

    examples = {"English": [("Salaries on the 28th?", "Can I pay salaries on the 28th?"),
                            ("Who to chase today?", "Who should I chase today?"),
                            ("Payments to stop?", "Which payments should I not make?"),
                            ("Fix my cash gap?", "How do I fix my cash gap?")],
                "Greek": [("Μισθοί στις 28;", "Μπορώ να πληρώσω μισθούς στις 28;"),
                          ("Ποιον να κυνηγήσω;", "Ποιον πρέπει να κυνηγήσω σήμερα;"),
                          ("Ποιες πληρωμές να σταματήσω;", "Ποιες πληρωμές να μην κάνω;"),
                          ("Ταμειακό κενό;", "Πώς καλύπτω το ταμειακό κενό;")]}[LANG]

    box = st.container(height=250)
    with box:
        st.chat_message("assistant").markdown(hello)
        for role, text in st.session_state.chat:
            st.chat_message(role).markdown(text)

    c1, c2 = st.columns(2)
    clicked = None
    for i, (label, q) in enumerate(examples):
        if (c1 if i % 2 == 0 else c2).button(label, key=f"ex_{i}", **WIDE):
            clicked = q
    with st.form("copilot_form", clear_on_submit=True, border=False):
        f1, f2 = st.columns([5, 1])
        typed = f1.text_input("Question", placeholder="Ask a question…", label_visibility="collapsed")
        sent = f2.form_submit_button("➤")
    question = clicked or (typed if sent and typed.strip() else None)

    if question:
        with box:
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
    if st.session_state.chat and st.button("Clear chat", key="clear_chat"):
        st.session_state.chat, st.session_state.history = [], []
        st.rerun()


with st.container(key="copilot_bubble"):
    with st.popover("☕ Ask Kalimera"):
        copilot_panel()
