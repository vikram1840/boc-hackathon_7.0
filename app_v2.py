"""
app_v2.py: Kalimera, story version for the pitch.  Run:  streamlit run app_v2.py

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

BLUE, GREY, DARK, SOFT = "#9ED6DC", "#C9CED6", "#17A2AE", "#F7F9FB"
st.set_page_config(page_title="Kalimera · cash and payment safety", page_icon="☕", layout="wide")
LOGO = (Path(__file__).resolve().parent / "assets" / "kalimera_logo.svg").read_text() \
    .replace("#3F6E9A", "#17A2AE").replace("#1F3A5A", "#0B6E77").replace("#A9C4DE", "#BFE6EA")
TEAL, TEAL_D, CORAL, CORAL_D = "#17A2AE", "#0B6E77", "#EE6A5F", "#C9463E"

# ---------------------------------------------------------------- look and feel
st.markdown("""
<style>
#MainMenu, footer, [data-testid="stDecoration"], .stAppDeployButton {display: none !important;}
header[data-testid="stHeader"] {background: transparent;}
.block-container {padding-top: 1.2rem; max-width: 1280px;}
.k-hero {display:flex; align-items:center; justify-content:space-between; gap:1.5rem;
         background:#EAF6F7; border:1px solid #CDEBEE; border-radius:18px; padding:1rem 1.6rem; margin-bottom:0.8rem;}
.k-brand {display:flex; align-items:center; gap:1.1rem;}
.k-brand svg {width:64px; height:66px;}
.k-name {font-size:2.3rem; font-weight:700; color:#1E3B42; line-height:1;}
.k-tag {font-size:1.02rem; color:#17A2AE; margin-top:0.35rem;}
.k-desc {font-size:0.86rem; color:#6B7787; margin-top:0.15rem;}
.k-side {text-align:right; font-size:0.85rem; color:#6B7787; line-height:1.6;}
.k-pill {display:inline-block; background:white; border:1px solid #CDEBEE; border-radius:999px;
         padding:0.1rem 0.7rem; color:#1E3B42; font-weight:600; margin-left:0.3rem;}
.stTabs [data-baseweb="tab-list"] {gap:0.4rem;}
.stTabs [data-baseweb="tab"] {font-size:1rem; padding:0.4rem 0.9rem; border-radius:10px 10px 0 0;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:16px !important; border-color:#E1E7EE !important;
         box-shadow:0 4px 14px rgba(31,58,90,0.06);}
.k-hello {font-size:1.6rem; font-weight:600; color:#1E3B42; margin:0.4rem 0 0.1rem 0;}
.k-sub {color:#6B7787; margin-bottom:0.8rem;}
.k-kick {font-size:0.8rem; letter-spacing:0.08em; color:#6B7787; font-weight:600;}
.k-big {font-size:1.9rem; font-weight:700; color:#1E3B42; line-height:1.15; margin:0.35rem 0;}
.k-big.warn {color:#D0524A;}
.k-line {color:#4A5566; font-size:0.95rem; min-height:2.8rem;}
.k-done {background:#EEF6F1; border:1px solid #CFE6D8; color:#24613F; border-radius:12px; padding:0.7rem 0.9rem;
         font-size:0.92rem; margin-top:0.6rem;}
[data-testid="stSidebar"] {background:#F3FAFB;}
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
# ---------------------------------------------------------------- left navigation (Jinius style)
PAGES = {"today": ("☕  Today", "☕  Σήμερα"), "outlook": ("📈  Cash outlook", "📈  Ταμειακή πρόβλεψη"),
         "gap": ("🧩  Close the gap", "🧩  Κάλυψη κενού"), "whatif": ("🔮  What-if", "🔮  Τι θα γινόταν αν"),
         "late": ("⏰  Late payers", "⏰  Καθυστερήσεις"), "safety": ("🛡️  Payment safety", "🛡️  Ασφάλεια πληρωμών")}
EXTRA = {"data": ("🔌  Connected data", "🔌  Συνδεδεμένα δεδομένα")}
if "page" not in st.session_state:
    st.session_state.page = "today"


def go_to(page: str):
    st.session_state.page = page


_L = 0 if st.session_state.get("lang", "English") == "English" else 1
with st.sidebar:
    st.markdown(f"<div class='k-side-brand'>{LOGO}<span>Kalimera</span></div>", unsafe_allow_html=True)
    st.caption("Kyriakou Dairy Ltd · Limassol")
    for _k, _lab in PAGES.items():
        st.button(_lab[_L], key=f"nav_{_k}", on_click=go_to, args=(_k,), **WIDE)
    st.divider()
    st.caption("Settings")
    for _k, _lab in EXTRA.items():
        st.button(_lab[_L], key=f"nav_{_k}", on_click=go_to, args=(_k,), **WIDE)
    lang = st.radio("Language / Γλώσσα", ["English", "Ελληνικά"], horizontal=True, key="lang")
    LANG = "Greek" if lang == "Ελληνικά" else "English"
    apply_holds = st.toggle("Hold suspicious payments", value=True,
                            help="Payments the fraud check flags are kept out of the forecast")
    st.caption(f"Demo date {TODAY:%d %b %Y} · fictional business")
PAGE = st.session_state.page
st.markdown(f"<style>.st-key-nav_{PAGE} button {{background: #DFF2F4 !important;}}"
            f".st-key-nav_{PAGE} button p {{color: #0B6E77 !important; font-weight: 700;}}</style>",
            unsafe_allow_html=True)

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


# ---------------------------------------------------------------- 0. Today: three answers, three clicks
if PAGE == "today":
    hello, sub = {"English": ("Kalimera, Andreas ☕", "Three things need you today, before your coffee gets cold."),
                  "Greek": ("Καλημέρα, Ανδρέα ☕", "Τρία πράγματα σας χρειάζονται σήμερα, πριν κρυώσει ο καφές σας.")}[LANG]
    st.markdown(f"<div class='k-hello'>{hello}</div><div class='k-sub'>{sub}</div>", unsafe_allow_html=True)
    c_cash, c_safe, c_owed = st.columns(3, gap="medium")

    def spark(daily, color, after=None):
        f = go.Figure()
        f.add_scatter(x=daily.date, y=daily.balance, mode="lines", line=dict(color=color, width=2.5,
                      dash="dot" if after is not None else "solid"), name="Today's path")
        if after is not None:
            f.add_scatter(x=after.date, y=after.balance, mode="lines", line=dict(color="#17A2AE", width=3),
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
            st.plotly_chart(spark(plan.daily_before, "#D0524A" if not fixed else "#9AA5B1",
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
                st.caption("Click the copy icon (top right of the box) to copy the email.")
                try:
                    st.code(st.session_state[rkey], language=None, wrap_lines=True)
                except TypeError:                       # older Streamlit without wrap_lines
                    st.code(st.session_state[rkey], language=None)
        else:
            st.markdown("<div class='k-big'>Nobody is late</div>", unsafe_allow_html=True)

    if any(st.session_state.get(k) for k in ("today_fix", "today_hold", "today_rem_English", "today_rem_Greek")):
        if st.button("↺ Reset demo", key="btn_reset_today"):
            for k in ("today_fix", "today_hold", "today_rem_English", "today_rem_Greek"):
                st.session_state.pop(k, None)
            st.rerun()
    st.caption("Numbers are computed by the forecast and payment checks; the AI only writes the words. "
               "Details are in the other tabs.")

# ---------------------------------------------------------------- helpers for the story pages
from actions import FUNDING_DELAY_DAYS, SAFETY_BUFFER        # noqa: E402


def page_head(title: str, sub: str = ""):
    st.markdown(f"<div class='k-title'>{title}</div><div class='k-sub'>{sub}</div>", unsafe_allow_html=True)


def kpi(col, label, value, sub="", tone=""):
    with col.container(border=True):
        st.markdown(f"<div class='k-kpi-l'>{label}</div><div class='k-kpi-v {tone}'>{value}</div>"
                    f"<div class='k-kpi-s'>{sub}&nbsp;</div>", unsafe_allow_html=True)


def go_to(page: str):
    st.session_state.page = page


def _sync(src: str, dst: str):
    st.session_state[dst] = st.session_state[src]


def _show_on_outlook():
    st.session_state.show_funding = True
    st.session_state.page = "outlook"


def signed(x: float) -> str:
    return f"+€{x:,.0f}" if x >= 0 else f"−€{abs(x):,.0f}"


def balance_chart(base, other=None, other_name="", height=360):
    f = go.Figure()
    if other is None:
        f.add_scatter(x=base.date, y=base.balance, name="Forecast", line=dict(color=TEAL_D, width=3))
    else:
        f.add_scatter(x=base.date, y=base.balance, name="Today's path",
                      line=dict(color="#8A949E", width=2.5, dash="dot"))
        f.add_scatter(x=other.date, y=other.balance, name=other_name, line=dict(color=TEAL, width=3.5))
    low = base.loc[base.balance.idxmin()]
    if low.balance < 0:
        f.add_scatter(x=[low.date], y=[low.balance], mode="markers+text", marker=dict(color=CORAL, size=11),
                      text=[f"{low.date:%d %b} · {eur(low.balance)}"], textposition="bottom center",
                      textfont=dict(color=CORAL_D), showlegend=False)
    f.add_hline(y=0, line_color="#C9CED6", line_dash="dot")
    f.update_layout(height=height, plot_bgcolor="white", paper_bgcolor="white", font=dict(size=13),
                    margin=dict(l=10, r=10, t=30, b=10),
                    legend=dict(orientation="h", y=1.1, x=1, xanchor="right"),
                    yaxis=dict(title="EUR", gridcolor="#EEF1F4", zeroline=False),
                    xaxis=dict(showgrid=False, tickformat="%d %b"))
    return f


def funding_curve(plan, use_inv: bool, use_od: bool):
    """Balance path with the selected parts of the funding plan."""
    b = plan.daily_before[["date", "balance"]].copy()
    day = TODAY + pd.Timedelta(days=FUNDING_DELAY_DAYS)
    if use_inv and len(plan.financed):
        b.loc[b.date >= day, "balance"] += float(plan.financed.advance.sum())
        for r in plan.financed.itertuples():
            b.loc[b.date >= pd.Timestamp(r.expected_payment), "balance"] -= float(r.advance + r.fee)
    od = plan.summary["overdraft_needed"] if use_od else 0
    if od:
        b.loc[b.date >= day, "balance"] += od
    return b


CHART_CFG = {"displayModeBar": False}
PLAN = build_gap_plan(res, tables) if s["first_negative_date"] else None
SEL_INV, SEL_OD = st.session_state.get("sel_inv", True), st.session_state.get("sel_od", True)

# ---------------------------------------------------------------- 1. Cash outlook
if PAGE == "outlook":
    if s["first_negative_date"]:
        weeks = max(1, (pd.Timestamp(s["first_negative_date"]) - TODAY).days // 7)
        page_head(f"Cash runs out on {s['first_negative_date']:%d %B}.",
                  f"Andreas sees it {weeks} weeks ahead, not on the day the payment bounces.")
    else:
        page_head("Cash stays positive.", "No gap in the next 60 days.")

    after = funding_curve(PLAN, SEL_INV, SEL_OD) if PLAN is not None else None
    if PLAN is not None:
        ok = after.balance.min() >= 0
        b1, b2 = st.columns([4, 1.3], vertical_alignment="center")
        b1.markdown(f"<div class='k-banner ok'><b>{'A funding plan covers this gap' if ok else 'A funding plan reduces this gap'}</b>"
                    f"<br>Bank of Cyprus invoice finance"
                    f"{' + a short overdraft' if SEL_OD and PLAN.summary['overdraft_needed'] else ''} keeps your "
                    f"balance at {eur(after.balance.min())} or more. Illustrative terms, not an approved offer.</div>",
                    unsafe_allow_html=True)
        b2.button("Review funding plan →", type="primary", on_click=go_to, args=("gap",), key="to_gap", **WIDE)

    show_f = PLAN is not None and st.session_state.get("show_funding", False)
    k = st.columns(3)
    kpi(k[0], "Cash today", eur(s["start_balance"]), f"{TODAY:%d %B} · closing balance")
    if show_f:
        low = after.loc[after.balance.idxmin()]
        nneg = int((after.balance < 0).sum())
        kpi(k[1], "Lowest balance, with funding", eur(low.balance), f"{low.date:%d %b}",
            "good" if low.balance >= 0 else "warn")
        kpi(k[2], "Days below zero", nneg, "with the funding plan", "good" if nneg == 0 else "warn")
    else:
        kpi(k[1], "Lowest balance, next 60 days", eur(s["lowest_balance"]), f"{s['lowest_date']:%d %b}",
            "warn" if s["lowest_balance"] < 0 else "")
        base_daily = PLAN.daily_before if PLAN is not None else res.daily
        kpi(k[2], "Days below zero", int((base_daily.balance < 0).sum()), "if nothing changes",
            "warn" if s["first_negative_date"] else "")

    with st.container(border=True):
        h1, h2 = st.columns([3, 1.4], vertical_alignment="center")
        h1.markdown("**Your bank balance, next 60 days**")
        if PLAN is not None:
            show_f = h2.toggle("Show funding plan", value=show_f, key="tg_funding")
            st.session_state.show_funding = show_f
        base_daily = PLAN.daily_before if PLAN is not None else res.daily
        st.plotly_chart(balance_chart(base_daily, after if show_f else None, "With funding plan"),
                        config=CHART_CFG, key="ch_outlook", **WIDE)

    st.markdown("**Why it happens**")
    for line in s["drivers"][:3]:
        st.markdown(f"- {line}")

# ---------------------------------------------------------------- 2. Close the gap
if PAGE == "gap":
    page_head("A plan you can inspect.", "Preview the funding and the repayment before anything goes to the bank.")
    if PLAN is None:
        st.success("No cash gap in the next 60 days, so no funding is needed.")
    else:
        p = PLAN.summary
        after = funding_curve(PLAN, SEL_INV, SEL_OD)
        funded = (p["advance_total"] if SEL_INV else 0) + (p["overdraft_needed"] if SEL_OD else 0)
        low = after.balance.min()
        k = st.columns(3)
        kpi(k[0], "Cash gap if nothing changes", eur(p["gap_before"]), f"lowest point, {s['lowest_date']:%d %b}", "warn")
        kpi(k[1], "Funding selected", eur(funded), "invoice advance + overdraft")
        kpi(k[2], "Lowest balance with the plan", eur(low),
            f"above the €{SAFETY_BUFFER:,.0f} safety buffer" if low >= SAFETY_BUFFER
            else ("stays positive" if low >= 0 else "still below zero"), "good" if low >= 0 else "warn")

        left, right = st.columns([1.05, 1], gap="medium")
        with left.container(border=True):
            st.markdown("**Proposed funding mix**")
            fday = TODAY + pd.Timedelta(days=FUNDING_DELAY_DAYS)
            who = ", ".join(sorted(PLAN.financed.customer.unique())) if len(PLAN.financed) else ""
            if len(PLAN.financed):
                st.checkbox(f"Finance {p['invoices_financed']} Jinius invoices · {eur(p['advance_total'])}",
                            value=SEL_INV, key="cb_inv", on_change=_sync, args=("cb_inv", "sel_inv"))
                st.caption(f"80% paid to you on {fday:%d %b}, against invoices from {who} (reliable payers). "
                           f"Fee about {eur(p['fee_total'])}. Repaid automatically when they pay.")
            if p["overdraft_needed"]:
                st.checkbox(f"Short overdraft · {eur(p['overdraft_needed'])}", value=SEL_OD, key="cb_od",
                            on_change=_sync, args=("cb_od", "sel_od"))
                st.caption(f"Temporary limit from {fday:%d %b} to keep a €{SAFETY_BUFFER:,.0f} safety buffer. "
                           "Repaid from later customer payments.")
            with st.expander("Invoices in the plan"):
                st.dataframe(PLAN.financed.rename(columns={
                    "invoice_id": "Invoice", "customer": "Customer", "invoice_amount": "Invoice €",
                    "expected_payment": "Customer pays", "advance": "You get €", "fee": "Fee €"}),
                    hide_index=True, **WIDE,
                    column_config={c: st.column_config.NumberColumn(format="€%.0f")
                                   for c in ["Invoice €", "You get €", "Fee €"]})
            c1, c2 = st.columns(2)
            c1.button("Show on cash outlook", type="primary", on_click=_show_on_outlook, key="gap_show", **WIDE)
            if c2.button("Request from Bank of Cyprus", key="gap_req", **WIDE):
                st.session_state.req_sent = True
            if st.session_state.get("req_sent"):
                st.success("Request prepared for your Bank of Cyprus relationship manager (demo). The invoices are "
                           "already verified in Jinius, so no extra paperwork is needed.")
            st.caption("Illustrative terms, not a Bank of Cyprus offer.")
        with right.container(border=True):
            st.markdown("**Before and after**")
            st.plotly_chart(balance_chart(PLAN.daily_before, after, "With funding plan", height=380),
                            config=CHART_CFG, key="ch_gap", **WIDE)

# ---------------------------------------------------------------- 3. What-if (simple)
if PAGE == "whatif":
    from whatif import PRESETS as WI, _summary as wi_summary, apply_whatif, verdict
    page_head("Test a decision before you make it.",
              "Pick one change and see what it does to your cash in the next 60 days.")
    names = list(WI)
    default = next((i for i, n in enumerate(names) if n.startswith("Hire")), 0)
    choice = st.selectbox("Scenario", names, index=default, key="wi_simple")
    w = apply_whatif(res, WI[choice])
    base, new = wi_summary(res.daily, s["start_balance"]), w.summary
    diff = new["lowest_balance"] - base["lowest_balance"]
    better = diff >= 0
    st.markdown(f"<div class='k-banner {'ok' if better else 'warn'}'><b>"
                f"{'This helps your cash.' if better else 'Check this before you decide.'}</b><br>"
                f"{verdict(base, new)}</div>", unsafe_allow_html=True)
    k = st.columns(3)
    kpi(k[0], "Lowest point today", eur(base["lowest_balance"]), f"{base['lowest_date']:%d %b}",
        "warn" if base["lowest_balance"] < 0 else "")
    kpi(k[1], "Lowest point with this change", eur(new["lowest_balance"]), f"{new['lowest_date']:%d %b}",
        "warn" if new["lowest_balance"] < 0 else "good")
    kpi(k[2], "Difference", signed(diff), "better" if better else "more cash pressure", "good" if better else "warn")
    with st.container(border=True):
        st.plotly_chart(balance_chart(res.daily, w.daily, "With this change"), config=CHART_CFG,
                        key="ch_wi", **WIDE)
    if w.changes:
        st.caption("What changed: " + "; ".join(w.changes))


# ---------------------------------------------------------------- 2. Late payers
if PAGE == "late":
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
if PAGE == "safety":
    page_head("Stop the scam before the money leaves.", "Every supplier payment is checked: bank details, amounts, duplicates and new suppliers.")
    checks = {k[4:]: v for k, v in st.session_state.items() if str(k).startswith("chk_")}
    log = build_log(tables, scored, checks, confirmed=confirmed)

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

    st.divider()
    st.markdown("### 🗂️ Decision log")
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
if PAGE == "data":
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
.st-key-copilot_bubble button {border-radius: 999px; padding: 0.6rem 1.2rem; background: #17A2AE; color: white;
                               border: none; box-shadow: 0 6px 18px rgba(47,58,72,0.25); font-weight: 600;}
.st-key-copilot_bubble button:hover {background: #12909B; color: white;}

[data-testid="stSidebar"] {background: #FFFFFF !important; border-right: 1px solid #E6EBEE;}
.k-side-brand {display: flex; align-items: center; gap: 0.6rem; font-size: 1.5rem; font-weight: 700; color: #1E3B42;}
.k-side-brand svg {width: 36px; height: 38px;}
[class*="st-key-nav_"] {margin-bottom: -0.55rem;}
[class*="st-key-nav_"] button {justify-content: flex-start !important; background: transparent; border: none !important;
    border-radius: 14px; padding: 0.6rem 0.9rem; box-shadow: none;}
[class*="st-key-nav_"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-nav_"] button p {font-size: 1.02rem; color: #33424A; text-align: left;}
[class*="st-key-nav_"] button:hover {background: #F1F8F9 !important;}
/* ---- v2: Jinius-style palette, page navigation, story pages, visible copilot */
.st-key-nav [role="radiogroup"] {gap: 0.3rem; flex-wrap: wrap; border-bottom: 1px solid #E3E8EC; padding-bottom: 0.55rem;}
.st-key-nav label[data-baseweb="radio"] {padding: 0.45rem 0.85rem; border-radius: 12px; margin: 0; cursor: pointer;}
.st-key-nav label[data-baseweb="radio"] > div:first-child {display: none;}
.st-key-nav label[data-baseweb="radio"]:hover {background: #F1F8F9;}
.st-key-nav label[data-baseweb="radio"]:has(input:checked) {background: #DFF2F4;}
.st-key-nav label[data-baseweb="radio"]:has(input:checked) p {color: #0B6E77; font-weight: 700;}
.st-key-nav label p {font-size: 1rem; color: #3A4750;}
button[kind="primary"], [data-testid="stBaseButton-primary"] {background: #17A2AE !important; border-color: #17A2AE !important; color: white !important;}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {background: #12909B !important; border-color: #12909B !important;}
.k-title {font-size: 2rem; font-weight: 700; color: #1E3B42; margin: 0.6rem 0 0.1rem 0; letter-spacing: -0.01em;}
.k-banner {border-radius: 14px; padding: 0.9rem 1.2rem; font-size: 0.98rem; color: #33424A; margin: 0.3rem 0 0.8rem 0;}
.k-banner b {font-size: 1.15rem;}
.k-banner.ok {background: #E6F5F6; border: 1px solid #C4E7EA;} .k-banner.ok b {color: #0B6E77;}
.k-banner.warn {background: #FDF0EE; border: 1px solid #F6D2CD;} .k-banner.warn b {color: #C9463E;}
.k-kpi-l {color: #5F6B74; font-size: 0.92rem;}
.k-kpi-v {font-size: 2rem; font-weight: 700; color: #1E3B42; margin: 0.2rem 0;}
.k-kpi-v.warn {color: #C9463E;} .k-kpi-v.good {color: #0B7A84;}
.k-kpi-s {color: #7A8590; font-size: 0.85rem;}
.st-key-copilot_bubble button {padding: 0.85rem 1.6rem !important; background: #EE6A5F !important; font-size: 1.05rem;
    box-shadow: 0 8px 24px rgba(238,106,95,0.45) !important; animation: kpulse 2.4s infinite;}
.st-key-copilot_bubble button:hover {background: #DD564B !important;}
.st-key-copilot_bubble button p {color: white !important; font-size: 1.05rem; font-weight: 700;}
@keyframes kpulse {0% {box-shadow: 0 0 0 0 rgba(238,106,95,0.55);} 70% {box-shadow: 0 0 0 16px rgba(238,106,95,0);}
                   100% {box-shadow: 0 0 0 0 rgba(238,106,95,0);}}
.st-key-copilot_bubble::before {content: "Ask me anything · Ρωτήστε με"; position: absolute; bottom: 4.3rem; right: 0.2rem;
    background: white; color: #1E3B42; border: 1px solid #E3E8EC; border-radius: 12px; padding: 0.35rem 0.75rem;
    font-size: 0.85rem; white-space: nowrap; box-shadow: 0 4px 12px rgba(0,0,0,0.08);}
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
