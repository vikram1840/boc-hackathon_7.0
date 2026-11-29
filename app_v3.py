"""
app_v3.py: Kalimera, owner-first version.  Run:  streamlit run app_v3.py

Built for a busy small-business owner: one question per page, one answer sentence, one button.
Every number for the accountant sits in "Details for your accountant" sections.
Everything switches between English and Greek.

Pages: Today · My money plan · Customers · Suppliers · (settings) Connected accounts
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from actions import FUNDING_DELAY_DAYS, SAFETY_BUFFER, build_gap_plan   # noqa: E402
from forecast import build_forecast                                      # noqa: E402
from fraud import held_invoice_numbers, score_payments                   # noqa: E402
from fraud_log import build_log                                          # noqa: E402
from loader import TODAY, current_balance, load_tables                   # noqa: E402
from receivables import late_payer_list, payer_scores                    # noqa: E402
import supplier_check as sc                                              # noqa: E402

_ver = tuple(int(x) for x in st.__version__.split(".")[:2])
WIDE = {"width": "stretch"} if _ver >= (1, 46) else {"use_container_width": True}
TEAL, TEAL_D, CORAL, CORAL_D, AMBER = "#17A2AE", "#0B6E77", "#EE6A5F", "#C9463E", "#E0A32E"
BLUE, GREY, DARK, SOFT = "#9ED6DC", "#C9CED6", TEAL, "#F7F9FB"

st.set_page_config(page_title="Kalimera", page_icon="☕", layout="wide")
LOGO = (Path(__file__).resolve().parent / "assets" / "kalimera_logo.svg").read_text() \
    .replace("#3F6E9A", "#17A2AE").replace("#1F3A5A", "#0B6E77").replace("#A9C4DE", "#BFE6EA")

# ---------------------------------------------------------------- language helpers
GR = st.session_state.get("lang", "English") == "Ελληνικά"
LANG = "Greek" if GR else "English"


def L(en: str, el: str) -> str:
    """Pick the English or Greek text."""
    return el if GR else en


M_LONG = ["Ιανουαρίου", "Φεβρουαρίου", "Μαρτίου", "Απριλίου", "Μαΐου", "Ιουνίου", "Ιουλίου", "Αυγούστου",
          "Σεπτεμβρίου", "Οκτωβρίου", "Νοεμβρίου", "Δεκεμβρίου"]
M_SHORT = ["Ιαν", "Φεβ", "Μαρ", "Απρ", "Μαΐ", "Ιουν", "Ιουλ", "Αυγ", "Σεπ", "Οκτ", "Νοε", "Δεκ"]


def fd(d) -> str:
    """Long date: 28 June / 28 Ιουνίου."""
    d = pd.Timestamp(d)
    return f"{d.day} {M_LONG[d.month - 1]}" if GR else f"{d.day} {d:%B}"


def fds(d) -> str:
    """Short date: 28 Jun / 28 Ιουν."""
    d = pd.Timestamp(d)
    return f"{d.day} {M_SHORT[d.month - 1]}" if GR else f"{d.day} {d:%b}"


def eur(x: float) -> str:
    s = f"€{abs(x):,.0f}"
    if GR:
        s = s.replace(",", ".")
    return ("−" + s) if x < 0 else s


@st.cache_data
def get_data():
    tables = load_tables()
    return tables, score_payments(tables)


tables, scored = get_data()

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

st.markdown("""<style>
[data-testid="stSidebar"] {background: #FFFFFF !important; border-right: 1px solid #E6EBEE;}
.k-side-brand {display: flex; align-items: center; gap: 0.6rem; font-size: 1.5rem; font-weight: 700; color: #1E3B42;}
.k-side-brand svg {width: 36px; height: 38px;}
[class*="st-key-nav_"] {margin-bottom: -0.55rem;}
[class*="st-key-nav_"] button {justify-content: flex-start !important; background: transparent; border: none !important;
    border-radius: 14px; padding: 0.6rem 0.9rem; box-shadow: none;}
[class*="st-key-nav_"] button > div {justify-content: flex-start; width: 100%;}
[class*="st-key-nav_"] button p {font-size: 1.05rem; color: #33424A; text-align: left;}
[class*="st-key-nav_"] button:hover {background: #F1F8F9 !important;}
button[kind="primary"], [data-testid="stBaseButton-primary"] {background: #17A2AE !important; border-color: #17A2AE !important; color: white !important;}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {background: #12909B !important; border-color: #12909B !important;}
.k-title {font-size: 2rem; font-weight: 700; color: #1E3B42; margin: 0.4rem 0 0.1rem 0; letter-spacing: -0.01em;}
.k-answer {font-size: 1.35rem; color: #33424A; margin: 0.2rem 0 1rem 0;}
.k-answer b.warn {color: #C9463E;} .k-answer b.good {color: #0B7A84;}
.k-box-h {font-size: 1.15rem; font-weight: 700; color: #1E3B42; margin-bottom: 0.3rem;}
.k-result {border-radius: 12px; padding: 0.7rem 0.9rem; font-size: 1rem; margin: 0.5rem 0;}
.k-result.ok {background: #E6F5F6; border: 1px solid #C4E7EA; color: #0B6E77;}
.k-result.warn {background: #FDF0EE; border: 1px solid #F6D2CD; color: #B23E36;}
.k-result.amber {background: #FFF6E5; border: 1px solid #F3DDB0; color: #8A5A00;}
.k-pay {display: flex; align-items: center; gap: 1rem;}
.k-pay .tag {font-weight: 700; border-radius: 999px; padding: 0.25rem 0.8rem; font-size: 0.95rem; white-space: nowrap;}
.tag.HOLD {background: #FDE8E6; color: #B23E36;} .tag.REVIEW {background: #FFF3DC; color: #8A5A00;}
.tag.PAY {background: #E3F4F1; color: #0B6E77;}
.k-pay .who {font-size: 1.15rem; font-weight: 700; color: #1E3B42; flex: 1;}
.k-pay .amt {font-size: 1.3rem; font-weight: 700; color: #1E3B42;}
.k-why {color: #4A5566; margin: 0.35rem 0 0.1rem 0;} .k-do {color: #0B6E77; font-weight: 600;}
.k-cust {display: flex; align-items: baseline; gap: 1rem;}
.k-cust .who {font-size: 1.15rem; font-weight: 700; color: #1E3B42; flex: 1;}
.k-cust .amt {font-size: 1.3rem; font-weight: 700; color: #C9463E;}
.k-offer {border-left: 4px solid #17A2AE; background: #F6FBFB; border-radius: 0; padding: 0.8rem 1rem; margin: 0.6rem 0;}
.k-off-h {font-weight: 700; color: #1E3B42; font-size: 1.05rem; margin-bottom: 0.4rem;}
.k-off-r {display: flex; justify-content: space-between; gap: 1rem; padding: 0.3rem 0; border-bottom: 1px solid #E3EEF0; font-size: 0.95rem;}
.k-off-r span:first-child {color: #5F6B74; white-space: nowrap;} .k-off-r span:last-child {text-align: right; color: #1E3B42;}
.k-off-n {font-size: 0.78rem; color: #7A8590; margin-top: 0.45rem;}
.k-bills {width: 100%; border-collapse: collapse; margin-top: 0.6rem; font-size: 0.95rem;}
.k-bills th {text-align: left; color: #6A7B80; font-weight: 600; font-size: 0.82rem; padding: 0.35rem 0.5rem; border-bottom: 1px solid #E3EEF0;}
.k-bills td {padding: 0.45rem 0.5rem; border-bottom: 1px solid #F0F4F5; color: #1E3B42;}
.k-bills .r {text-align: right; font-weight: 600;} .b-ok {color: #0B7A84;} .b-no {color: #C9463E; font-weight: 600;}
[data-testid="InputInstructions"] {display: none !important;}
.k-phone {width: 300px; height: 520px; margin: 0 auto; border-radius: 42px; border: 10px solid #1E2A30; position: relative;
    background: linear-gradient(170deg, #17A2AE 0%, #0B6E77 55%, #12474F 100%); padding: 2.4rem 0.9rem 1rem 0.9rem;
    box-shadow: 0 14px 34px rgba(30,59,66,0.25); font-family: -apple-system, "Segoe UI", sans-serif;}
.k-notch {position: absolute; top: 8px; left: 50%; transform: translateX(-50%); width: 90px; height: 22px; background: #1E2A30; border-radius: 14px;}
.k-time {text-align: center; color: white; font-size: 3.2rem; font-weight: 300; line-height: 1; margin-top: 0.4rem;}
.k-date {text-align: center; color: rgba(255,255,255,0.85); font-size: 0.95rem; margin-bottom: 1rem;}
.k-notif {background: rgba(255,255,255,0.93); border-radius: 18px; padding: 0.65rem 0.8rem; color: #1E3B42; font-size: 0.84rem; line-height: 1.38;}
.k-nh {display: flex; align-items: center; gap: 0.4rem; margin-bottom: 0.3rem; font-size: 0.8rem;}
.k-app {background: #17A2AE; border-radius: 6px; padding: 0 0.25rem;} .k-via {margin-left: auto; color: #7A8590;}
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- left menu
PAGES = {"today": ("☕  Today", "☕  Σήμερα"), "plan": ("💶  My money plan", "💶  Το πλάνο μου"),
         "customers": ("👥  Customers", "👥  Πελάτες"), "suppliers": ("🏭  Suppliers", "🏭  Προμηθευτές")}
EXTRA = {"data": ("⚙️  Connected accounts", "⚙️  Συνδεδεμένοι λογαριασμοί")}
if "page" not in st.session_state:
    st.session_state.page = "today"


def go_to(page: str):
    st.session_state.page = page


with st.sidebar:
    st.markdown(f"<div class='k-side-brand'>{LOGO}<span>Kalimera</span></div>", unsafe_allow_html=True)
    st.caption(L("Kyriakou Dairy Ltd · Limassol", "Kyriakou Dairy Ltd · Λεμεσός"))
    for _k, _lab in PAGES.items():
        st.button(_lab[1 if GR else 0], key=f"nav_{_k}", on_click=go_to, args=(_k,), **WIDE)
    st.divider()
    st.caption(L("Settings", "Ρυθμίσεις"))
    for _k, _lab in EXTRA.items():
        st.button(_lab[1 if GR else 0], key=f"nav_{_k}", on_click=go_to, args=(_k,), **WIDE)
    apply_holds = st.toggle(L("Keep suspicious payments on hold", "Κράτηση ύποπτων πληρωμών"), value=True,
                            key="holds")
    st.caption(L(f"Demo date {fd(TODAY)} {TODAY.year} · fictional business",
                 f"Ημερομηνία demo {fd(TODAY)} {TODAY.year} · φανταστική επιχείρηση"))
PAGE = st.session_state.page
st.markdown(f"<style>.st-key-nav_{PAGE} button {{background: #DFF2F4 !important;}}"
            f".st-key-nav_{PAGE} button p {{color: #0B6E77 !important; font-weight: 700;}}</style>",
            unsafe_allow_html=True)


def details(label_en="Details for your accountant", label_el="Λεπτομέρειες για τον λογιστή σας"):
    return st.expander("📋 " + L(label_en, label_el), expanded=ACC)


def title(text: str, answer_html: str = ""):
    st.markdown(f"<div class='k-title'>{text}</div>"
                + (f"<div class='k-answer'>{answer_html}</div>" if answer_html else ""), unsafe_allow_html=True)


# ---------------------------------------------------------------- the numbers (computed once)
confirmed = {k[3:] for k in st.session_state if str(k).startswith("ok_")}
confirmed_inv = set(scored.loc[scored.payment_id.isin(confirmed), "supplier_invoice_no"])
held = (held_invoice_numbers(scored) - confirmed_inv) if apply_holds else set()
res = build_forecast(tables, held_invoice_nos=held)
s = res.summary
PLAN = build_gap_plan(res, tables) if s["first_negative_date"] else None
late = late_payer_list(tables)

# ---------------------------------------------------------------- header (sticky, Jinius-style)
st.markdown("""<style>
header[data-testid="stHeader"] {pointer-events: none; background: #FFFFFF;} header[data-testid="stHeader"] * {pointer-events: auto;}
[data-testid="stLayoutWrapper"]:has(> .st-key-hero), [data-testid="stVerticalBlockBorderWrapper"]:has(> .st-key-hero) {position: sticky; top: 3.2rem; z-index: 990;}
.st-key-hero {background: #EAF6F7; border: 1px solid #CDEBEE; border-radius: 16px; padding: 0.9rem 1.3rem 1.2rem 1.3rem; min-height: 6.6rem;
    box-shadow: 0 -1.2rem 0 0.4rem #FFFFFF, 0 6px 16px rgba(30,59,66,0.08); margin-bottom: 0.4rem;}
.k-brand2 {display: flex; align-items: center; gap: 0.9rem; padding-bottom: 0.35rem;}
.k-brand2 svg {width: 46px; height: 48px; flex: none;}
.k-brand2 .n {font-size: 1.75rem; font-weight: 700; color: #1E3B42; line-height: 1;}
.k-brand2 .t {font-size: 0.95rem; color: #0B7A84; margin-top: 0.2rem;}
.k-brand2 .d {font-size: 0.8rem; color: #6A7B80;}
.k-by {font-size: 0.8rem; color: #6A7B80; text-align: right; margin-top: 0.15rem; padding-bottom: 0.35rem;}
.st-key-hdr_lang [data-baseweb="select"] > div {border-radius: 999px; background: white; min-height: 2.3rem; font-weight: 700;}
.st-key-hdr_reset button {border-radius: 999px; min-height: 2.3rem; background: white;}
.st-key-hdr_reset button p {font-size: 0.85rem; white-space: nowrap;}
.st-key-hdr_view button p {font-size: 0.9rem; white-space: nowrap;} .st-key-hdr_view [data-testid="stButtonGroup"] > div {flex-wrap: nowrap;}
</style>""", unsafe_allow_html=True)

def reset_demo():
    """Put the demo back to its starting state (cards, fixes, what-ifs, checks, payments, reminders)."""
    for k in list(st.session_state.keys()):
        k = str(k)
        if k in ("today_fix", "today_hold", "sel_inv", "sel_od", "req_sent", "erp_on") or \
                k.startswith(("today_rem_", "ok_", "paid_", "chk_", "rem_", "wis_", "wicb_")):
            st.session_state.pop(k, None)


with st.container(key="hero"):
    h1, h2, h3, h4 = st.columns([4.8, 2.8, 1.3, 1.1], vertical_alignment="center")
    h1.markdown(f"""<div class="k-brand2">{LOGO}<div><div class="n">Kalimera</div>
<div class="t">{L("Your business, checked before your first coffee.", "Η επιχείρησή σας, ελεγμένη πριν τον πρώτο σας καφέ.")}</div>
<div class="d">{L("Cash-flow planning and payment protection for small businesses · by <b>Bank of Cyprus</b>, inside <b>Jinius</b>",
                  "Προγραμματισμός ταμειακών ροών και προστασία πληρωμών για μικρές επιχειρήσεις · από την <b>Τράπεζα Κύπρου</b>, στο <b>Jinius</b>")}</div></div></div>""",
                unsafe_allow_html=True)
    VIEWS = {"owner": L("👤 Owner", "👤 Ιδιοκτήτης"), "accountant": L("📋 Accountant", "📋 Λογιστής")}
    with h2.container(key="hdr_view"):
        if "view" not in st.session_state:
            st.session_state.view = "owner"
        try:
            st.segmented_control(L("View", "Προβολή"), list(VIEWS), key="view", format_func=lambda k: VIEWS[k],
                                 label_visibility="collapsed")
        except AttributeError:                                     # older Streamlit
            st.radio(L("View", "Προβολή"), list(VIEWS), key="view", format_func=lambda k: VIEWS[k],
                     horizontal=True, label_visibility="collapsed")
    with h4.container(key="hdr_reset"):
        st.button("↺ " + L("Reset", "Επαναφορά"), key="btn_reset_today", on_click=reset_demo,
                  help=L("Reset the demo to its starting state", "Επαναφορά του demo στην αρχική κατάσταση"), **WIDE)
    with h3.container(key="hdr_lang"):
        st.selectbox("Language", ["English", "Ελληνικά"], key="lang", label_visibility="collapsed",
                     format_func=lambda x: "🌐 EN" if x == "English" else "🌐 ΕΛ")
ACC = st.session_state.get("view") == "accountant"

# ---------------------------------------------------------------- shared helpers
REASON = {
    "iban_not_on_file": ("Bank account not on file for this supplier",
                         "Ο λογαριασμός δεν είναι καταχωρημένος για αυτόν τον προμηθευτή"),
    "iban_changed_recently": ("Bank details changed recently", "Τα τραπεζικά στοιχεία άλλαξαν πρόσφατα"),
    "change_by_email": ("The change came by email", "Η αλλαγή ζητήθηκε με email"),
    "iban_country_mismatch": ("Bank account is in a different country", "Ο λογαριασμός είναι σε άλλη χώρα"),
    "duplicate_invoice_no": ("This invoice was already paid", "Αυτό το τιμολόγιο έχει ήδη πληρωθεί"),
    "duplicate_amount_30d": ("Same amount already paid this month", "Το ίδιο ποσό πληρώθηκε ήδη αυτόν τον μήνα"),
    "amount_over_3x": ("More than 3 times the usual amount", "Πάνω από 3 φορές το συνηθισμένο ποσό"),
    "amount_over_2x": ("More than 2 times the usual amount", "Πάνω από 2 φορές το συνηθισμένο ποσό"),
    "new_supplier_7d": ("New supplier, added this week", "Νέος προμηθευτής, προστέθηκε αυτή την εβδομάδα"),
    "first_payment": ("First payment to this supplier", "Πρώτη πληρωμή σε αυτόν τον προμηθευτή"),
    "urgency": ("Pressure to pay urgently", "Πίεση για επείγουσα πληρωμή"),
    "round_amount": ("Unusual round amount", "Ασυνήθιστα στρογγυλό ποσό"),
    "not_in_register": ("Not found in the company register", "Δεν βρέθηκε στο μητρώο εταιρειών"),
    "struck_off": ("Company is not active in the register", "Η εταιρεία δεν είναι ενεργή στο μητρώο"),
    "registered_recently": ("Company registered very recently", "Η εταιρεία εγγράφηκε πολύ πρόσφατα"),
    "shared_iban": ("Same bank account used by another supplier",
                    "Ο ίδιος λογαριασμός ανήκει σε άλλον προμηθευτή"),
    "velocity_new_iban": ("Several payments to a new account in one day",
                          "Πολλές πληρωμές σε νέο λογαριασμό σε μία μέρα"),
    "split_below_limit": ("Invoices split just under the approval limit",
                          "Τιμολόγια σπασμένα λίγο κάτω από το όριο έγκρισης"),
    "vop_no_match": ("Name does not match the bank account", "Το όνομα δεν ταιριάζει με τον λογαριασμό"),
}
DECISION = {"HOLD": ("🛑 Don't pay yet", "🛑 Μην πληρώσετε ακόμη"),
            "REVIEW": ("⚠️ Check first", "⚠️ Ελέγξτε πρώτα"),
            "PAY": ("✅ Safe to pay", "✅ Ασφαλές για πληρωμή")}
RATING = {"A": ("🙂 Reliable", "🙂 Αξιόπιστος"), "B": ("😐 Slow", "😐 Αργός"), "C": ("😟 Worrying", "😟 Ανησυχητικός")}
TONE = {"final notice": ("Final notice", "Τελική ειδοποίηση"), "firm: call + email": ("Call and email", "Τηλέφωνο και email"),
        "friendly": ("Friendly reminder", "Φιλική υπενθύμιση"), "none": ("No need yet", "Όχι ακόμη")}


def reasons_of(row) -> list:
    return [L(*REASON[s]) if s in REASON else s for s in row.signals]


def action_of(row) -> str:
    if any(x in row.signals for x in ("iban_changed_recently", "change_by_email", "iban_not_on_file",
                                      "iban_country_mismatch", "vop_no_match", "shared_iban")):
        return L(f"Call {row.supplier} on the phone number you already have, not the one in the email.",
                 f"Τηλεφωνήστε στην {row.supplier} στον αριθμό που ήδη έχετε, όχι σε αυτόν του email.")
    if any(x in row.signals for x in ("duplicate_invoice_no", "duplicate_amount_30d")):
        return L("Check your records: you may have paid this already.",
                 "Ελέγξτε τα αρχεία σας: ίσως το έχετε ήδη πληρώσει.")
    return L(f"Confirm the invoice with {row.supplier} before paying.",
             f"Επιβεβαιώστε το τιμολόγιο με την {row.supplier} πριν πληρώσετε.")


def pay_link(lp) -> str:
    code = "".join(ch for ch in str(lp["name"]).upper() if ch.isalnum())[:10]
    return L(f"\n\n💳 Pay now by card or bank transfer: https://kalimera.demo/pay/{code}-{int(lp['overdue_amount'])}",
             f"\n\n💳 Πληρώστε τώρα με κάρτα ή έμβασμα: https://kalimera.demo/pay/{code}-{int(lp['overdue_amount'])}")


def reminder_text(lp) -> str:
    return _reminder_body(lp) + pay_link(lp)


def _reminder_body(lp) -> str:
    import config
    from copilot import draft_reminder
    try:
        if config.get("ANTHROPIC_API_KEY"):
            return draft_reminder(lp, LANG)
    except Exception:
        pass
    if GR:
        return (f"Αγαπητοί {lp['name']},\n\nΘα θέλαμε να σας υπενθυμίσουμε φιλικά ότι το ποσό των "
                f"{eur(lp['overdue_amount'])} είναι πλέον ληξιπρόθεσμο. Θα μπορούσατε να μας ενημερώσετε πότε "
                f"να αναμένουμε την πληρωμή;\n\nΜε εκτίμηση,\nΑνδρέας, Kyriakou Dairy")
    return (f"Dear {lp['name']},\n\nA friendly reminder that {eur(lp['overdue_amount'])} is now overdue. "
            f"Could you let us know when we can expect payment?\n\nKind regards,\nAndreas, Kyriakou Dairy")


def show_copyable(text: str):
    st.caption(L("Click the copy icon (top right of the box) to copy.",
                 "Πατήστε το εικονίδιο αντιγραφής (πάνω δεξιά) για αντιγραφή."))
    try:
        st.code(text, language=None, wrap_lines=True)
    except TypeError:
        st.code(text, language=None)


def funding_curve(base, use_inv: bool, use_od: bool, plan=None):
    """Balance path with the selected parts of the Bank of Cyprus plan added."""
    b = base[["date", "balance"]].copy()
    PLAN = plan if plan is not None else globals()["PLAN"]
    if PLAN is None:
        return b
    day = TODAY + pd.Timedelta(days=FUNDING_DELAY_DAYS)
    if use_inv and len(PLAN.financed):
        b.loc[b.date >= day, "balance"] += float(PLAN.financed.advance.sum())
        for r in PLAN.financed.itertuples():
            b.loc[b.date >= pd.Timestamp(r.expected_payment), "balance"] -= float(r.advance + r.fee)
    if use_od and PLAN.summary["overdraft_needed"]:
        b.loc[b.date >= day, "balance"] += PLAN.summary["overdraft_needed"]
    return b


CHART_CFG = {"displayModeBar": False}


def add_line_red_below_zero(fig, df, name, color, width=3.0, dash="solid", showlegend=True):
    """Draw a balance line in its colour above zero and in red where the balance is below zero."""
    xs, ys = [], []
    d, b = list(df.date), list(df.balance)
    for i in range(len(b)):
        if i and (b[i - 1] < 0) != (b[i] < 0):            # insert the exact zero crossing
            t = b[i - 1] / (b[i - 1] - b[i])
            xs.append(d[i - 1] + (d[i] - d[i - 1]) * t)
            ys.append(0.0)
        xs.append(d[i]); ys.append(b[i])
    pos = [y if y >= 0 else None for y in ys]
    neg = [y if y <= 0 else None for y in ys]
    fig.add_scatter(x=xs, y=pos, name=name, mode="lines", connectgaps=False, showlegend=showlegend,
                    line=dict(color=color, width=width, dash=dash))
    fig.add_scatter(x=xs, y=neg, name=L("Short of money", "Έλλειμμα"), mode="lines", connectgaps=False,
                    showlegend=False, line=dict(color=CORAL_D, width=width, dash=dash), hoverinfo="skip")
from actions import ADVANCE_RATE_YEAR, SERVICE_FEE                       # noqa: E402
OD_RATE = 0.075           # short overdraft interest, per year (illustrative, bank-style)


def offer(use_inv: bool, use_od: bool, plan=None) -> dict | None:
    """What the owner receives, what it costs and when it is repaid (illustrative terms)."""
    PLAN = plan if plan is not None else globals()["PLAN"]
    if PLAN is None or not (use_inv or use_od):
        return None
    p = PLAN.summary
    day = TODAY + pd.Timedelta(days=FUNDING_DELAY_DAYS)
    end = pd.Timestamp(res.daily.date.max())
    o = {"day": day, "adv": 0.0, "adv_fee": 0.0, "od": 0.0, "od_int": 0.0, "od_due": end, "inv_from": None,
         "inv_to": None, "n_inv": 0}
    if use_inv and len(PLAN.financed):
        o.update(adv=float(PLAN.financed.advance.sum()), adv_fee=float(PLAN.financed.fee.sum()),
                 n_inv=len(PLAN.financed), inv_from=pd.Timestamp(PLAN.financed.expected_payment.min()),
                 inv_to=pd.Timestamp(PLAN.financed.expected_payment.max()))
    if use_od and p["overdraft_needed"]:
        o["od"] = float(p["overdraft_needed"])
        o["od_int"] = round(o["od"] * OD_RATE * (end - day).days / 365, 2)
    o["receive"] = o["adv"] + o["od"]
    o["cost"] = o["adv_fee"] + o["od_int"]
    o["repay"] = o["receive"] + o["cost"]
    o["pct"] = 100 * o["cost"] / o["receive"] if o["receive"] else 0
    return o


def pct(x: float) -> str:
    t = (f"{x:.2f}" if abs(x) < 1 else f"{x:.1f}") + "%"
    return t.replace(".", ",") if GR else t


def offer_box(o: dict):
    rows = [(L("Money you receive", "Ποσό που λαμβάνετε"), f"<b>{eur(o['receive'])}</b> · "
             + L(f"on {fd(o['day'])}", f"στις {fd(o['day'])}"))]
    if o["adv"]:
        rows.append((L("Invoice advance", "Προκαταβολή τιμολογίων"),
                     L(f"{eur(o['adv'])} on {o['n_inv']} approved invoices · interest {pct(ADVANCE_RATE_YEAR * 100)} a year "
                       f"+ {pct(SERVICE_FEE * 100)} service fee = <b>{eur(o['adv_fee'])}</b>",
                       f"{eur(o['adv'])} σε {o['n_inv']} εγκεκριμένα τιμολόγια · τόκος {pct(ADVANCE_RATE_YEAR * 100)} ετησίως "
                       f"+ {pct(SERVICE_FEE * 100)} προμήθεια = <b>{eur(o['adv_fee'])}</b>")))
    if o["od"]:
        rows.append((L("Overdraft", "Παρατράβηγμα"),
                     L(f"{eur(o['od'])} · interest {pct(OD_RATE * 100)} a year = <b>{eur(o['od_int'])}</b>",
                       f"{eur(o['od'])} · τόκος {pct(OD_RATE * 100)} ετησίως = <b>{eur(o['od_int'])}</b>")))
    rows.append((L("Total borrowing cost", "Συνολικό κόστος δανεισμού"),
                  f"<b>{eur(o['cost'])}</b> ({pct(o['pct'])} " + L("of the amount", "του ποσού") + ")"))
    rows.append((L("Total repayment", "Συνολική αποπληρωμή"), f"<b>{eur(o['repay'])}</b>"))
    due = []
    if o["adv"]:
        due.append(L(f"invoices: automatically when your customers pay ({fds(o['inv_from'])} – {fds(o['inv_to'])})",
                     f"τιμολόγια: αυτόματα όταν πληρώσουν οι πελάτες σας ({fds(o['inv_from'])} – {fds(o['inv_to'])})"))
    if o["od"]:
        due.append(L(f"overdraft: by {fd(o['od_due'])}", f"παρατράβηγμα: έως {fd(o['od_due'])}"))
    rows.append((L("Repayment due", "Αποπληρωμή"), "<br>".join(due)))
    html = "".join(f"<div class='k-off-r'><span>{a}</span><span>{b}</span></div>" for a, b in rows)
    st.markdown(f"<div class='k-offer'><div class='k-off-h'>🏦 {L('Bank of Cyprus offer to cover your gap', 'Προσφορά Τράπεζας Κύπρου για το κενό σας')}</div>"
                f"{html}<div class='k-off-n'>{L('Illustrative terms, not a binding offer. Final terms after Bank of Cyprus approval.', 'Ενδεικτικοί όροι, όχι δεσμευτική προσφορά. Τελικοί όροι μετά από έγκριση της Τράπεζας Κύπρου.')}</div></div>",
                unsafe_allow_html=True)

# ================================================================= 1. TODAY
if PAGE == "today":
    st.markdown(f"<div class='k-hello'>{L('Kalimera, Andreas ☕', 'Καλημέρα, Ανδρέα ☕')}</div>"
                f"<div class='k-sub'>{L('Three things need you today, before your coffee gets cold.', 'Τρία πράγματα σας χρειάζονται σήμερα, πριν κρυώσει ο καφές σας.')}</div>",
                unsafe_allow_html=True)
    c_cash, c_safe, c_owed = st.columns(3, gap="medium")

    def spark(daily, color, after=None):
        f = go.Figure()
        if after is not None:
            f.add_scatter(x=daily.date, y=daily.balance, mode="lines", line=dict(color="#9AA5B1", width=2, dash="dot"))
            add_line_red_below_zero(f, after, "", TEAL, 3)
        else:
            add_line_red_below_zero(f, daily, "", TEAL_D, 2.5)
        f.add_hline(y=0, line_color="#C9CED6", line_dash="dot")
        f.update_layout(height=150, margin=dict(l=0, r=0, t=4, b=0), showlegend=False,
                        plot_bgcolor="white", paper_bgcolor="white",
                        xaxis=dict(showgrid=False, tickformat="%d/%m"), yaxis=dict(showgrid=False, visible=False))
        return f

    with c_cash.container(border=True, key="card_cash"):
        st.markdown(f"<div class='k-kick'>💶 {L('CASH', 'ΧΡΗΜΑΤΑ')}</div>", unsafe_allow_html=True)
        if PLAN is not None:
            p = PLAN.summary
            st.markdown(f"<div class='k-big warn'>{L('You run short on', 'Θα σας λείψουν χρήματα στις')} "
                        f"{fd(s['first_negative_date'])}</div><div class='k-line'>"
                        f"{L('You will need about', 'Θα χρειαστείτε περίπου')} {eur(-s['lowest_balance'])}"
                        f"{L(', unless you act now.', ', αν δεν κάνετε κάτι τώρα.')}</div>", unsafe_allow_html=True)
            fixed = st.session_state.get("today_fix", False)
            st.plotly_chart(spark(PLAN.daily_before, CORAL if not fixed else "#9AA5B1",
                                  PLAN.daily_after if fixed else None),
                            config=CHART_CFG, key="spark_cash", **WIDE)
            if not fixed:
                if st.button(L("Fix it", "Διορθώστε το"), type="primary", key="btn_fix", **WIDE):
                    st.session_state.today_fix = True
                    st.session_state.sel_inv = st.session_state.sel_od = True
                    st.rerun()
            else:
                o = offer(True, True)
                st.markdown(f"<div class='k-done'>✅ <b>{L('Gap closed.', 'Το κενό καλύφθηκε.')}</b> "
                            + L(f"Bank of Cyprus advances {eur(p['advance_total'])} on {p['invoices_financed']} "
                                f"Jinius invoices + {eur(p['overdraft_needed'])} overdraft. "
                                f"<b>Cost {eur(o['cost'])}</b> ({pct(o['pct'])}).",
                                f"Η Τράπεζα Κύπρου προκαταβάλλει {eur(p['advance_total'])} σε "
                                f"{p['invoices_financed']} τιμολόγια Jinius + {eur(p['overdraft_needed'])} "
                                f"παρατράβηγμα. <b>Κόστος {eur(o['cost'])}</b> ({pct(o['pct'])}).") + "</div>",
                            unsafe_allow_html=True)
                st.button(L("See the full offer →", "Δείτε όλη την προσφορά →"), key="today_to_plan",
                          on_click=go_to, args=("plan",))
        else:
            st.markdown(f"<div class='k-big'>{L('Your money is fine', 'Τα χρήματά σας επαρκούν')}</div>",
                        unsafe_allow_html=True)

    with c_safe.container(border=True, key="card_safe"):
        st.markdown(f"<div class='k-kick'>🛡️ {L('PAYMENT SAFETY', 'ΑΣΦΑΛΕΙΑ ΠΛΗΡΩΜΩΝ')}</div>",
                    unsafe_allow_html=True)
        risky = scored[(scored.decision == "HOLD") & ~scored.payment_id.isin(confirmed)] \
            .sort_values("risk_score", ascending=False)
        if len(risky):
            r0, n = risky.iloc[0], len(risky)
            head = L(f"{n} payment{'s' if n > 1 else ''} look{'' if n > 1 else 's'} like a scam",
                     f"{n} {'πληρωμές μοιάζουν' if n > 1 else 'πληρωμή μοιάζει'} με απάτη")
            st.markdown(f"<div class='k-big warn'>{head}</div><div class='k-line'><b>{eur(r0.amount)} "
                        f"{L('to', 'προς')} {r0.supplier}</b><br>{reasons_of(r0)[0]}</div>", unsafe_allow_html=True)
            st.markdown(f"<div style='font-size:3.2rem;text-align:center;margin:0.6rem 0'>🛑</div>"
                        f"<div style='text-align:center;color:#6B7787;font-size:0.95rem;margin-bottom:0.8rem'>"
                        f"{eur(risky.amount.sum())} {L('at stake', 'σε κίνδυνο')}</div>", unsafe_allow_html=True)
            if not st.session_state.get("today_hold"):
                if st.button(L("Hold it", "Κρατήστε τη"), type="primary", key="btn_hold", **WIDE):
                    st.session_state.today_hold = True
                    st.rerun()
            else:
                st.markdown(f"<div class='k-done'>✅ <b>{L('Held.', 'Σε αναμονή.')}</b> "
                            + L(f"{eur(risky.amount.sum())} protected. Call {r0.supplier} on the number you "
                                f"already have.",
                                f"{eur(risky.amount.sum())} προστατεύτηκαν. Τηλεφωνήστε στην {r0.supplier} στον "
                                f"αριθμό που ήδη έχετε.") + "</div>", unsafe_allow_html=True)
                st.button(L("Open suppliers →", "Άνοιγμα προμηθευτών →"), key="today_to_sup",
                          on_click=go_to, args=("suppliers",))
        else:
            st.markdown(f"<div class='k-big'>{L('All payments look safe', 'Όλες οι πληρωμές φαίνονται ασφαλείς')}"
                        f"</div>", unsafe_allow_html=True)

    with c_owed.container(border=True, key="card_owed"):
        st.markdown(f"<div class='k-kick'>⏰ {L('MONEY OWED TO YOU', 'ΣΑΣ ΧΡΩΣΤΑΝΕ')}</div>",
                    unsafe_allow_html=True)
        if len(late):
            lp = late.sort_values("overdue_amount", ascending=False).iloc[0]
            st.markdown(f"<div class='k-big'>{lp['name']} {L('owes you', 'σας χρωστάει')} "
                        f"{eur(lp['overdue_amount'])}</div><div class='k-line'>"
                        + L(f"{int(lp['max_days_overdue'])} days late · usually {lp['usual_delay']:.0f} days",
                            f"{int(lp['max_days_overdue'])} ημέρες καθυστέρηση · συνήθως {lp['usual_delay']:.0f}")
                        + "</div>", unsafe_allow_html=True)
            st.markdown(f"<div style='font-size:3.2rem;text-align:center;margin:0.6rem 0'>✉️</div>"
                        f"<div style='text-align:center;color:#6B7787;font-size:0.95rem;margin-bottom:0.8rem'>"
                        f"{L(*TONE.get(lp['reminder_tone'], (lp['reminder_tone'],) * 2))}</div>",
                        unsafe_allow_html=True)
            rkey = f"today_rem_{LANG}"
            if rkey not in st.session_state:
                if st.button(L("Send reminder", "Αποστολή υπενθύμισης"), type="primary", key="btn_rem", **WIDE):
                    with st.spinner(L("Writing the reminder…", "Γράφω την υπενθύμιση…")):
                        st.session_state[rkey] = reminder_text(lp.to_dict())
                    st.rerun()
            else:
                st.markdown(f"<div class='k-done'>✅ <b>{L('Reminder ready.', 'Η υπενθύμιση είναι έτοιμη.')}</b>"
                            f"</div>", unsafe_allow_html=True)
                show_copyable(st.session_state[rkey])
        else:
            st.markdown(f"<div class='k-big'>{L('Nobody is late', 'Κανείς δεν καθυστερεί')}</div>",
                        unsafe_allow_html=True)

    # ---- the morning message on the owner's phone
    def morning_text() -> str:
        lines = [L("☕ Kalimera Andreas!", "☕ Καλημέρα Ανδρέα!")]
        if s["first_negative_date"]:
            lines.append(L(f"💶 Cash: you run short on {fd(s['first_negative_date'])} ({eur(s['lowest_balance'])}). "
                           f"Bank of Cyprus can cover it: tap to see the offer.",
                           f"💶 Χρήματα: σας λείπουν στις {fd(s['first_negative_date'])} ({eur(s['lowest_balance'])}). "
                           f"Η Τράπεζα Κύπρου μπορεί να το καλύψει: δείτε την προσφορά."))
        else:
            lines.append(L("💶 Cash: you're fine for the next 60 days.", "💶 Χρήματα: είστε εντάξει για 60 ημέρες."))
        rk = scored[(scored.decision == "HOLD") & ~scored.payment_id.isin(confirmed)]
        if len(rk):
            top = rk.sort_values("risk_score", ascending=False).iloc[0]
            lines.append(L(f"🛡️ {len(rk)} payments on hold ({eur(rk.amount.sum())}). Don't pay {top.supplier} "
                           f"until you call them.",
                           f"🛡️ {len(rk)} πληρωμές σε αναμονή ({eur(rk.amount.sum())}). Μην πληρώσετε την {top.supplier} "
                           f"πριν τους τηλεφωνήσετε."))
        if len(late):
            lp = late.sort_values("overdue_amount", ascending=False).iloc[0]
            lines.append(L(f"⏰ {lp['name']} owes you {eur(lp['overdue_amount'])} ({int(lp['max_days_overdue'])} days late).",
                           f"⏰ Η {lp['name']} σας χρωστάει {eur(lp['overdue_amount'])} ({int(lp['max_days_overdue'])} ημέρες "
                           f"καθυστέρηση)."))
        lines.append(L("Open Kalimera →", "Άνοιγμα Kalimera →"))
        return "\n".join(lines)

    st.markdown(f"<div class='k-box-h' style='margin-top:1.4rem'>📱 {L('Your morning message', 'Το πρωινό σας μήνυμα')}</div>"
                f"<div class='k-sub'>{L('Andreas, no app to open. Kalimera arrives with your coffee ☕', 'Ανδρέα, δεν χρειάζεται να ανοίξεις τίποτα. Το Kalimera έρχεται μαζί με τον καφέ σου ☕')}</div>",
                unsafe_allow_html=True)
    msg = morning_text()
    ph, cfg = st.columns([1, 1.25], gap="large")
    chan = st.session_state.get("mm_channel", "Viber")
    when = st.session_state.get("mm_time", "08:00")
    body = msg.replace("\n", "<br>")
    ph.markdown(f"""<div class="k-phone"><div class="k-notch"></div>
<div class="k-time">{when}</div><div class="k-date">{fd(TODAY)}</div>
<div class="k-notif"><div class="k-nh"><span class="k-app">☕</span><b>{'Kalimera' if chan != 'Email' else 'Email · Kalimera'}</b>
<span class="k-via">{chan} · {L('now', 'τώρα')}</span></div><div class="k-nb">{body}</div></div></div>""",
                unsafe_allow_html=True)
    with cfg:
        with st.container(border=True):
            st.radio(L("Send it by", "Αποστολή μέσω"), ["Viber", "SMS", "Email", L("Push", "Push")], key="mm_channel",
                     horizontal=True)
            st.selectbox(L("Every morning at", "Κάθε πρωί στις"), ["07:00", "07:30", "08:00", "08:30", "09:00"],
                         index=2, key="mm_time")
            st.toggle(L("Send me this every working day", "Στείλτε μου το κάθε εργάσιμη"), value=True, key="mm_on")
            import config
            topic = config.get("NTFY_TOPIC")
            if st.button("📲 " + L("Send to my phone now", "Αποστολή στο κινητό μου τώρα"), type="primary",
                         key="mm_send"):
                if topic:
                    try:
                        import requests
                        r = requests.post(f"https://ntfy.sh/{topic}", data=msg.encode("utf-8"),
                                          headers={"Title": "Kalimera", "Tags": "coffee", "Priority": "high"},
                                          timeout=6)
                        if r.ok:
                            st.success(L("Sent. Check your phone 📳", "Στάλθηκε. Δείτε το κινητό σας 📳"))
                        else:
                            st.warning(L(f"The push service answered {r.status_code}. The preview shows the message.",
                                         f"Η υπηρεσία απάντησε {r.status_code}. Η προεπισκόπηση δείχνει το μήνυμα."))
                    except Exception:
                        st.warning(L("No internet connection to the push service. The preview shows the message.",
                                     "Δεν υπάρχει σύνδεση με την υπηρεσία. Η προεπισκόπηση δείχνει το μήνυμα."))
                else:
                    st.info(L("Demo mode: add NTFY_TOPIC to .env to send a real push to your phone.",
                              "Λειτουργία demo: προσθέστε NTFY_TOPIC στο .env για πραγματική αποστολή."))
            st.caption(L("Numbers are computed by Kalimera, not written by the AI. In production the message goes "
                         "through Bank of Cyprus channels (app notification, Viber, SMS, email).",
                         "Οι αριθμοί υπολογίζονται από το Kalimera, όχι από την AI. Σε παραγωγή το μήνυμα στέλνεται "
                         "μέσω των καναλιών της Τράπεζας Κύπρου (ειδοποίηση εφαρμογής, Viber, SMS, email)."))


# ================================================================= 2. MY MONEY PLAN
WHATIF = [
    ("none", ("Nothing, keep things as they are", "Τίποτα, όλα ως έχουν"), None),
    ("metro", ("Metro pays a month late", "Η Metro πληρώσει με έναν μήνα καθυστέρηση"),
     {"customer_delay": {"Metro Fresh Markets": 30}}),
    ("staff", ("I hire 2 summer staff (€3,200 a month)", "Προσλάβω 2 εποχικούς (€3.200 τον μήνα)"),
     {"new_monthly_cost": (3200, "2026-07-01")}),
    ("sales", ("Sales go up 20%", "Οι πωλήσεις αυξηθούν 20%"), {"sales_change_pct": 20}),
    ("vat", ("I buy a new cheese vat (€12,000)", "Αγοράσω νέο καζάνι τυριού (€12.000)"),
     {"one_off": (12000, "2026-06-15")}),
    ("coral", ("Coral Bay pays what it owes on 10 June", "Η Coral Bay εξοφλήσει στις 10 Ιουνίου"),
     {"collect_at_risk": "2026-06-10"}),
    ("kokkinos", ("I pay Kokkinos Farm 2 weeks later", "Πληρώσω την Kokkinos Farm 2 εβδομάδες αργότερα"),
     {"supplier_delay": {"Kokkinos Farm": 14}}),
]


def _sync(src: str, dst: str):
    st.session_state[dst] = st.session_state[src]


if PAGE == "plan":
    from whatif import apply_whatif
    base = res.daily[["date", "balance"]].copy()
    if s["first_negative_date"]:
        title(L("Will I have enough money?", "Θα έχω αρκετά χρήματα;"),
              L(f"You'll run out of money on <b class='warn'>{fd(s['first_negative_date'])}</b>. "
                f"You'll need about <b class='warn'>{eur(-s['lowest_balance'])}</b>.",
                f"Τα χρήματά σας τελειώνουν στις <b class='warn'>{fd(s['first_negative_date'])}</b>. "
                f"Θα χρειαστείτε περίπου <b class='warn'>{eur(-s['lowest_balance'])}</b>."))
    else:
        title(L("Will I have enough money?", "Θα έχω αρκετά χρήματα;"),
              L("<b class='good'>Yes.</b> Your money is fine for the next 60 days.",
                "<b class='good'>Ναι.</b> Τα χρήματά σας επαρκούν για τις επόμενες 60 ημέρες."))

    sel_inv, sel_od = st.session_state.get("sel_inv", False), st.session_state.get("sel_od", False)
    wi_sel = [k for k, _, lev in WHATIF if lev and st.session_state.get(f"wis_{k}")]
    wi_levers = None
    for k in wi_sel:                                            # several "what ifs" combine into one scenario
        lev = dict((kk, ll) for kk, _, ll in WHATIF)[k]
        wi_levers = wi_levers or {}
        for name, val in lev.items():
            if isinstance(val, dict):
                wi_levers.setdefault(name, {}).update(val)
            elif isinstance(val, list):
                wi_levers.setdefault(name, []).extend(val)
            else:
                wi_levers[name] = val
    wi, P_USE = None, PLAN
    if wi_levers:
        # the "what if" changes the forecast, so the Bank of Cyprus plan is re-sized for the new gap
        from types import SimpleNamespace
        w = apply_whatif(res, wi_levers)
        wi = w.daily[["date", "balance"]].copy()
        ns = SimpleNamespace(daily=w.daily, events=w.events, at_risk=res.at_risk, summary={**res.summary, **w.summary})
        P_USE = build_gap_plan(ns, tables) if w.summary["first_negative_date"] else None
    start_line = wi if wi is not None else base
    fixed = funding_curve(start_line, sel_inv, sel_od, plan=P_USE) \
        if (sel_inv or sel_od) and P_USE is not None else None

    # ---- the one chart
    with st.container(border=True):
        f = go.Figure()
        lo = min(base.balance.min(), *(x.balance.min() for x in (fixed, wi) if x is not None), 0)
        f.add_hrect(y0=lo * 1.15 - 1000, y1=0, fillcolor="rgba(238,106,95,0.07)", line_width=0)
        if fixed is not None or wi is not None:
            f.add_scatter(x=base.date, y=base.balance, name=L("If nothing changes", "Αν δεν αλλάξει τίποτα"),
                          line=dict(color="#8A949E", width=2.5, dash="dot"))
        else:
            add_line_red_below_zero(f, base, L("If nothing changes", "Αν δεν αλλάξει τίποτα"), TEAL_D, 3.5)
        if fixed is not None:
            add_line_red_below_zero(f, fixed, L("With the fix" + (" + what if" if wi is not None else ""),
                                                "Με τη λύση" + (" + κι αν" if wi is not None else "")), TEAL, 3.5)
        if wi is not None:
            add_line_red_below_zero(f, wi, L("With your “what if”", "Με το «κι αν»"), AMBER, 3.5)
        f.add_vline(x=TODAY, line_color="#C9CED6")
        f.add_annotation(x=TODAY, y=1, yref="paper", text=L("today", "σήμερα"), showarrow=False,
                         xanchor="left", font=dict(color="#6A7B80"))
        f.add_hline(y=0, line_color="#C9CED6", line_dash="dot")
        f.update_layout(height=270, plot_bgcolor="white", paper_bgcolor="white", font=dict(size=13),
                        margin=dict(l=10, r=10, t=30, b=10), legend=dict(orientation="h", y=1.12, x=1, xanchor="right"),
                        yaxis=dict(title="€", gridcolor="#EEF1F4", zeroline=False),
                        xaxis=dict(showgrid=False, tickformat="%d/%m"))
        st.plotly_chart(f, config=CHART_CFG, key="ch_plan", **WIDE)

    left, right = st.columns(2, gap="medium")
    # ---- fix it
    with left.container(border=True):
        st.markdown(f"<div class='k-box-h'>🧩 {L('Fix it', 'Η λύση')}</div>", unsafe_allow_html=True)
        if P_USE is None:
            st.markdown(L("Nothing to fix: with these changes you stay positive." if wi is not None else "Nothing to fix.",
                          "Δεν χρειάζεται κάτι: με αυτές τις αλλαγές μένετε θετικοί." if wi is not None else "Δεν χρειάζεται κάτι."))
        else:
            p = P_USE.summary
            if wi is not None:
                st.caption("🔄 " + L("Re-sized for your “what if”.", "Προσαρμοσμένο στο «κι αν» σας."))
            if len(P_USE.financed):
                st.checkbox(L(f"Bank of Cyprus pays you {eur(p['advance_total'])} now, on "
                              f"{p['invoices_financed']} invoices your customers already approved",
                              f"Η Τράπεζα Κύπρου σας δίνει {eur(p['advance_total'])} τώρα, για "
                              f"{p['invoices_financed']} τιμολόγια που έχουν ήδη εγκρίνει οι πελάτες σας"),
                            value=sel_inv, key="cb_inv", on_change=_sync, args=("cb_inv", "sel_inv"))
            if p["overdraft_needed"]:
                st.checkbox(L(f"Short overdraft of {eur(p['overdraft_needed'])}",
                              f"Βραχυπρόθεσμο παρατράβηγμα {eur(p['overdraft_needed'])}"),
                            value=sel_od, key="cb_od", on_change=_sync, args=("cb_od", "sel_od"))
            if fixed is not None:
                low = fixed.balance.min()
                if low >= SAFETY_BUFFER:
                    st.markdown(f"<div class='k-result ok'>✅ " + L(f"You never go below {eur(low)}.",
                                f"Δεν πέφτετε ποτέ κάτω από {eur(low)}.") + "</div>", unsafe_allow_html=True)
                elif low >= 0:
                    st.markdown(f"<div class='k-result ok'>✅ " + L("You stay positive.", "Μένετε θετικοί.")
                                + "</div>", unsafe_allow_html=True)
                else:
                    st.markdown(f"<div class='k-result warn'>⚠️ " + L(f"Still short {eur(-low)}.",
                                f"Λείπουν ακόμη {eur(-low)}.") + "</div>", unsafe_allow_html=True)
                offer_box(offer(sel_inv, sel_od, plan=P_USE))
                if st.button(L("Send request to my bank", "Αποστολή αιτήματος στην τράπεζά μου"),
                             type="primary", key="plan_req"):
                    st.session_state.req_sent = True
                if st.session_state.get("req_sent"):
                    st.success(L("Sent to your Bank of Cyprus relationship manager (demo). The invoices are "
                                 "already verified in Jinius, so no paperwork.",
                                 "Στάλθηκε στον υπεύθυνο σχέσεων της Τράπεζας Κύπρου (demo). Τα τιμολόγια είναι "
                                 "ήδη επαληθευμένα στο Jinius, χωρίς έγγραφα."))
            else:
                st.caption(L("Tick an option to see the effect on the chart.",
                             "Επιλέξτε για να δείτε την επίδραση στο γράφημα."))
    # ---- what if
    with right.container(border=True):
        st.markdown(f"<div class='k-box-h'>🤔 {L('What if…?', 'Κι αν…;')}</div>", unsafe_allow_html=True)
        st.caption(L("Tick one or more.", "Επιλέξτε ένα ή περισσότερα."))
        for k, lab, lev in WHATIF:
            if lev:
                st.checkbox(L(*lab), value=st.session_state.get(f"wis_{k}", False), key=f"wicb_{k}",
                            on_change=_sync, args=(f"wicb_{k}", f"wis_{k}"))
        if wi is not None:
            diff = wi.balance.min() - base.balance.min()
            if abs(diff) < 1:
                st.markdown("<div class='k-result ok'>" + L("No real change to your lowest balance.",
                            "Καμία ουσιαστική αλλαγή στο χαμηλότερο υπόλοιπο.") + "</div>", unsafe_allow_html=True)
            elif diff > 0:
                st.markdown("<div class='k-result ok'>👍 " + L(f"Your lowest balance improves by {eur(diff)}.",
                            f"Το χαμηλότερο υπόλοιπο βελτιώνεται κατά {eur(diff)}.") + "</div>",
                            unsafe_allow_html=True)
            else:
                st.markdown("<div class='k-result amber'>⚠️ " + L(f"You'd be short {eur(-diff)} more at the lowest point.",
                            f"Θα σας λείπουν {eur(-diff)} επιπλέον στο χαμηλότερο σημείο.") + "</div>",
                            unsafe_allow_html=True)

    # ---- bills coming up
    BILL_GR = {"Salaries (14 staff)": "Μισθοί (14 υπάλληλοι)", "Social insurance & GHS": "Κοινωνικές Ασφαλίσεις & ΓεΣΥ",
               "Rent: production unit": "Ενοίκιο μονάδας παραγωγής", "Bank of Cyprus loan repayment": "Δόση δανείου Τράπεζας Κύπρου",
               "Electricity": "Ρεύμα (ΑΗΚ)", "Water": "Νερό", "VAT payment": "Πληρωμή ΦΠΑ",
               "Equipment & product insurance": "Ασφάλιση εξοπλισμού και προϊόντων", "Bank fees": "Τραπεζικά τέλη"}
    ICON = {"payroll": "👥", "tax": "🏛️", "rent": "🏠", "loan": "🏦", "utilities": "💡", "insurance": "🛡️", "bank": "🏦"}
    horizon = TODAY + pd.Timedelta(days=30)
    bills = res.events[(res.events.amount < 0) & (res.events.source.isin(["obligation", "open purchase invoice"]))
                       & (res.events.date <= horizon)].sort_values("date")
    path = (fixed if fixed is not None else start_line).set_index("date").balance
    rows_html = ""
    for b in bills.itertuples():
        if b.source == "obligation":
            what = f"{ICON.get(b.category, '📄')} " + (BILL_GR.get(b.detail, b.detail) if GR else b.detail)
        else:
            what = f"🏭 {b.party} · " + L("invoice", "τιμολόγιο") + f" {b.detail}"
        bal = float(path.get(pd.Timestamp(b.date), 0))
        ok = bal >= 0
        status = (f"<span class='b-ok'>✅ {L('Covered', 'Καλύπτεται')}</span>" if ok
                  else f"<span class='b-no'>⚠️ {L('Not enough money that day', 'Δεν φτάνουν τα χρήματα')}</span>")
        rows_html += (f"<tr><td>{fds(b.date)}</td><td>{what}</td><td class='r'>{eur(-b.amount)}</td>"
                      f"<td>{status}</td></tr>")
    n_short = int(sum(float(path.get(pd.Timestamp(d), 0)) < 0 for d in bills.date))
    with st.container(border=True):
        st.markdown(f"<div class='k-box-h'>📅 {L('Bills in the next 30 days', 'Λογαριασμοί τις επόμενες 30 ημέρες')}</div>"
                    + L(f"{len(bills)} bills · {eur(-bills.amount.sum())} in total · ",
                        f"{len(bills)} λογαριασμοί · {eur(-bills.amount.sum())} συνολικά · ")
                    + (f"<b style='color:#C9463E'>{L(f'{n_short} not covered', f'{n_short} δεν καλύπτονται')}</b>" if n_short
                       else f"<b style='color:#0B7A84'>{L('all covered', 'όλοι καλύπτονται')}</b>")
                    + f"<table class='k-bills'><tr><th>{L('Date', 'Ημ/νία')}</th><th>{L('What', 'Τι')}</th>"
                    f"<th class='r'>{L('Amount', 'Ποσό')}</th><th></th></tr>{rows_html}</table>",
                    unsafe_allow_html=True)
        st.caption(L("Suspicious supplier payments on hold are not listed. Tick “Fix it” to see which bills become covered.",
                     "Οι ύποπτες πληρωμές σε αναμονή δεν εμφανίζονται. Επιλέξτε «Η λύση» για να δείτε ποιοι καλύπτονται."))

    # ---- accountant
    with details():
        if PLAN is not None and len(PLAN.financed):
            st.markdown("**" + L("Invoices in the financing plan", "Τιμολόγια στο σχέδιο χρηματοδότησης") + "**")
            st.dataframe(PLAN.financed.rename(columns={
                "invoice_id": L("Invoice", "Τιμολόγιο"), "customer": L("Customer", "Πελάτης"),
                "invoice_amount": L("Invoice €", "Τιμολόγιο €"),
                "expected_payment": L("Customer pays", "Πληρωμή πελάτη"),
                "advance": L("Advance €", "Προκαταβολή €"), "fee": L("Fee €", "Χρέωση €")}),
                hide_index=True, **WIDE)
        st.markdown("**" + L("Money in and out by week", "Έσοδα και έξοδα ανά εβδομάδα") + "**")
        ev = res.events.copy()
        ev["week"] = ev.date.dt.to_period("W").dt.start_time
        wk = ev.groupby("week").amount.agg(money_in=lambda x: x[x > 0].sum(), money_out=lambda x: -x[x < 0].sum())
        wk["end_balance"] = s["start_balance"] + (wk.money_in - wk.money_out).cumsum()
        wk = wk.reset_index()
        wk["week"] = wk.week.map(fds)
        st.dataframe(wk.rename(columns={"week": L("Week of", "Εβδομάδα"), "money_in": L("Money in €", "Έσοδα €"),
                                        "money_out": L("Money out €", "Έξοδα €"),
                                        "end_balance": L("Balance at week end €", "Υπόλοιπο τέλους εβδομάδας €")}),
                     hide_index=True, **WIDE,
                     column_config={c: st.column_config.NumberColumn(format="%.0f") for c in
                                    [L("Money in €", "Έσοδα €"), L("Money out €", "Έξοδα €"),
                                     L("Balance at week end €", "Υπόλοιπο τέλους εβδομάδας €")]})
        st.download_button("⬇️ " + L("Export for Excel (CSV)", "Εξαγωγή για Excel (CSV)"),
                           wk.to_csv(index=False).encode("utf-8-sig"), "kalimera_cash_by_week.csv", key="dl_weeks")
        st.caption(L(f"{len(held)} suspicious supplier payments are left out while on hold. Forecast from bank "
                     "transactions, open Jinius invoices and regular bills.",
                     f"{len(held)} ύποπτες πληρωμές προμηθευτών δεν υπολογίζονται όσο είναι σε αναμονή. Πρόβλεψη "
                     "από τραπεζικές κινήσεις, ανοιχτά τιμολόγια Jinius και τακτικούς λογαριασμούς."))

# ================================================================= 3. CUSTOMERS
if PAGE == "customers":
    total = float(late.overdue_amount.sum()) if len(late) else 0
    title(L("Who owes you money?", "Ποιος σας χρωστάει;"),
          L(f"<b class='warn'>{len(late)} customers</b> to call today · <b class='warn'>{eur(total)}</b> overdue.",
            f"<b class='warn'>{len(late)} πελάτες</b> για τηλέφωνο σήμερα · <b class='warn'>{eur(total)}</b> "
            f"ληξιπρόθεσμα."))
    for r in late.sort_values("overdue_amount", ascending=False).itertuples():
        with st.container(border=True):
            mood = L("😟 Unusually late", "😟 Ασυνήθιστη καθυστέρηση") if r.abnormal \
                else L("🙂 A bit late", "🙂 Λίγο καθυστερημένα")
            st.markdown(f"<div class='k-cust'><span class='who'>{r.name}</span>"
                        f"<span class='amt'>{eur(r.overdue_amount)}</span></div>"
                        f"<div class='k-why'>{mood} · " + L(f"{r.max_days_overdue} days late, usually {r.usual_delay:.0f}",
                        f"{r.max_days_overdue} ημέρες καθυστέρηση, συνήθως {r.usual_delay:.0f}")
                        + f" · {L(*TONE.get(r.reminder_tone, (r.reminder_tone,) * 2))}</div>",
                        unsafe_allow_html=True)
            key = f"rem_{r.customer_id}_{LANG}"
            if key not in st.session_state:
                if st.button("✉️ " + L("Write reminder", "Γράψτε υπενθύμιση"), key=f"btn_{key}"):
                    with st.spinner(L("Writing…", "Γράφω…")):
                        st.session_state[key] = reminder_text(r._asdict())
                    st.rerun()
            else:
                show_copyable(st.session_state[key])

    st.markdown("#### " + L("All customers", "Όλοι οι πελάτες"))
    sc_ = payer_scores(tables)[["name", "segment", "open_amount", "overdue_amount", "max_days_overdue",
                                "usual_delay", "grade"]].copy()
    sc_["grade"] = sc_.grade.map(lambda g: L(*RATING.get(g, (g, g))))
    cols = {"name": L("Customer", "Πελάτης"), "segment": L("Type", "Τύπος"), "open_amount": L("Open €", "Ανοιχτά €"),
            "overdue_amount": L("Overdue €", "Ληξιπρόθεσμα €"),
            "max_days_overdue": L("Days late (max)", "Ημέρες καθυστέρησης (μέγ.)"),
            "usual_delay": L("Usually late (days)", "Συνήθης καθυστέρηση (ημέρες)"), "grade": L("Rating", "Αξιολόγηση")}
    st.dataframe(sc_.rename(columns=cols), hide_index=True, **WIDE,
                 column_config={cols["open_amount"]: st.column_config.NumberColumn(format="%.0f"),
                                cols["overdue_amount"]: st.column_config.NumberColumn(format="%.0f"),
                                cols["usual_delay"]: st.column_config.NumberColumn(format="%.0f")})
    with details():
        full = payer_scores(tables)
        st.dataframe(full, hide_index=True, **WIDE)
        st.download_button("⬇️ " + L("Export for Excel (CSV)", "Εξαγωγή για Excel (CSV)"),
                           full.to_csv(index=False).encode("utf-8-sig"), "kalimera_customers.csv", key="dl_cust")
        st.caption(L("Rating: 🙂 Reliable = pays close to terms (can be financed) · 😐 Slow · 😟 Worrying.",
                     "Αξιολόγηση: 🙂 Αξιόπιστος = πληρώνει κοντά στους όρους (χρηματοδοτείται) · 😐 Αργός · "
                     "😟 Ανησυχητικός."))

# ================================================================= 4. SUPPLIERS
if PAGE == "suppliers":
    flagged = scored[(scored.decision != "PAY") & ~scored.payment_id.isin(confirmed)]
    title(L("Is it safe to pay?", "Είναι ασφαλές να πληρώσετε;"),
          L(f"<b class='warn'>{len(flagged)} of {len(scored)}</b> payments need you before you pay · "
            f"<b class='good'>{eur(flagged.amount.sum())}</b> protected.",
            f"<b class='warn'>{len(flagged)} από {len(scored)}</b> πληρωμές χρειάζονται έλεγχο · "
            f"<b class='good'>{eur(flagged.amount.sum())}</b> προστατεύονται."))
    for r in scored.sort_values("risk_score", ascending=False).itertuples():
        dec = "PAY" if r.payment_id in confirmed else r.decision
        with st.container(border=True):
            st.markdown(f"<div class='k-pay'><span class='tag {dec}'>{L(*DECISION[dec])}</span>"
                        f"<span class='who'>{r.supplier}</span><span class='amt'>{eur(r.amount)}</span></div>",
                        unsafe_allow_html=True)
            if r.payment_id in confirmed:
                st.markdown(f"<div class='k-why'>{L('Confirmed genuine by you.', 'Επιβεβαιώθηκε από εσάς.')}</div>",
                            unsafe_allow_html=True)
            elif dec != "PAY":
                why = " · ".join(reasons_of(r)[:2])
                st.markdown(f"<div class='k-why'>{why}</div><div class='k-do'>👉 {action_of(r)}</div>",
                            unsafe_allow_html=True)
                if st.button(L("I checked, it's genuine: pay it", "Το έλεγξα, είναι γνήσιο: πληρωμή"),
                             key=f"okbtn_{r.payment_id}"):
                    st.session_state[f"ok_{r.payment_id}"] = True
                    st.rerun()
            else:
                st.markdown(f"<div class='k-why'>{L('Known supplier, usual bank account and amount.', 'Γνωστός προμηθευτής, συνήθης λογαριασμός και ποσό.')}</div>",
                            unsafe_allow_html=True)
            if dec == "PAY":
                if st.session_state.get(f"paid_{r.payment_id}"):
                    st.markdown(f"<div class='k-do'>✅ {L(f'Paid {eur(r.amount)} through Bank of Cyprus (demo).', f'Πληρώθηκαν {eur(r.amount)} μέσω Τράπεζας Κύπρου (demo).')}</div>",
                                unsafe_allow_html=True)
                elif st.button("💳 " + L(f"Pay {eur(r.amount)} now", f"Πληρωμή {eur(r.amount)} τώρα"),
                               key=f"pay_{r.payment_id}"):
                    st.session_state[f"paid_{r.payment_id}"] = True
                    st.rerun()
            if dec != "PAY" or ACC:
                with details():
                    st.caption(f"{L('Invoice', 'Τιμολόγιο')} {r.supplier_invoice_no} · IBAN {r.iban} · "
                               f"{L('risk score', 'βαθμός κινδύνου')} {r.risk_score}/100")
                    for x in reasons_of(r):
                        st.markdown(f"- 🔺 {x}")
                    for t in r.trust:
                        st.markdown(f"- 🛡️ {t}")
                    if dec != "PAY" and sc.eligible(tables, r):
                        ch = sc.build_challenge(tables, r)
                        st.markdown("**🔐 " + L("Ask the supplier something only the real one knows",
                                               "Ρωτήστε τον προμηθευτή κάτι που ξέρει μόνο ο πραγματικός") + "**")
                        st.info(ch.message)
                        c1, c2, c3 = st.columns(3)
                        outcome = None
                        if c1.button(L("Real supplier answers", "Απαντά ο πραγματικός"), key=f"g_{r.payment_id}"):
                            outcome = sc.verify(ch, *sc.simulated_answer(ch, True))
                        if c2.button(L("Fraudster answers", "Απαντά απατεώνας"), key=f"f_{r.payment_id}"):
                            outcome = sc.verify(ch, *sc.simulated_answer(ch, False))
                        if c3.button(L("No answer in 24 h", "Καμία απάντηση σε 24 ώρες"), key=f"n_{r.payment_id}"):
                            outcome = sc.verify(ch, [], None)
                        if outcome:
                            st.session_state[f"chk_{r.payment_id}"] = (outcome, sc.apply(r, outcome))
                            st.rerun()
                        if f"chk_{r.payment_id}" in st.session_state:
                            out, res2 = st.session_state[f"chk_{r.payment_id}"]
                            st.markdown(f"**{L(*DECISION[res2['new_decision']])}** · "
                                        f"{L('risk', 'κίνδυνος')} {r.risk_score} → {res2['new_score']}")

    # ---- new supplier
    st.markdown("#### 🆕 " + L("Adding a new supplier? Check them first", "Νέος προμηθευτής; Ελέγξτε τον πρώτα"))
    from trust import PRESETS as NS_PRESETS, check_new_supplier
    with st.container(border=True):
        ex = st.selectbox(L("Example", "Παράδειγμα"), list(NS_PRESETS), key="ns_preset")
        pv = NS_PRESETS[ex]
        a1, a2, a3 = st.columns([3, 2, 3])
        n_name = a1.text_input(L("Company name", "Επωνυμία"), pv["name"], key=f"nsn_{ex}")
        n_vat = a2.text_input(L("VAT number", "Αριθμός ΦΠΑ"), pv["vat"], key=f"nsv_{ex}")
        n_iban = a3.text_input("IBAN", pv["iban"], key=f"nsi_{ex}")
        ns = check_new_supplier(n_name, n_vat, n_iban, pv["country"], pv["amount"], pv["urgent"], TODAY)
        msg = {"PAY": ("ok", L("✅ Looks genuine. Safe to pay.", "✅ Φαίνεται γνήσιος. Ασφαλές για πληρωμή.")),
               "REVIEW": ("amber", L("⚠️ Check by phone before the first payment.",
                                     "⚠️ Ελέγξτε τηλεφωνικά πριν την πρώτη πληρωμή.")),
               "HOLD": ("warn", L("🛑 Don't pay. This looks like a fake company or account.",
                                  "🛑 Μην πληρώσετε. Μοιάζει με ψεύτικη εταιρεία ή λογαριασμό."))}[ns["decision"]]
        st.markdown(f"<div class='k-result {msg[0]}'>{msg[1]}</div>", unsafe_allow_html=True)
        with details():
            st.dataframe(ns["checks"], hide_index=True, **WIDE)
            st.caption(L("Demo: name-to-IBAN and VAT answers are simulated; company register is a sample.",
                         "Demo: οι έλεγχοι ονόματος-IBAN και ΦΠΑ είναι προσομοίωση· το μητρώο είναι δείγμα."))

    # ---- history for the accountant
    with st.expander("🗂️ " + L("History of payment checks", "Ιστορικό ελέγχων πληρωμών"), expanded=ACC):
        checks = {k[4:]: v for k, v in st.session_state.items() if str(k).startswith("chk_")}
        log = build_log(tables, scored, checks, confirmed=confirmed)
        k1, k2, k3 = st.columns(3)
        k1.metric(L("Checks logged", "Καταγεγραμμένοι έλεγχοι"), len(log))
        k2.metric(L("Money protected", "Χρήματα που προστατεύτηκαν"),
                  eur(log[log.decision.isin(["HOLD", "REVIEW"])].amount.sum()))
        k3.metric(L("False alarms", "Ψευδείς συναγερμοί"), int(log.action_taken.str.contains("Paid").sum()))
        lg = log.copy()
        lg["decision"] = lg.decision.map(lambda d: L(*DECISION.get(d, (d, d))))
        st.dataframe(lg.rename(columns={
            "logged_on": L("Date", "Ημερομηνία"), "type": L("Type", "Τύπος"), "party": L("Supplier", "Προμηθευτής"),
            "reference": L("Reference", "Αναφορά"), "amount": L("Amount €", "Ποσό €"),
            "risk_score": L("Risk", "Κίνδυνος"), "decision": L("Decision", "Απόφαση"),
            "reason": L("Reason", "Αιτία"), "action_taken": L("Action taken", "Ενέργεια"),
            "status": L("Status", "Κατάσταση")}), hide_index=True, **WIDE,
            column_config={L("Date", "Ημερομηνία"): st.column_config.DateColumn(format="DD/MM/YYYY")})
        st.download_button("⬇️ " + L("Export for Excel (CSV)", "Εξαγωγή για Excel (CSV)"),
                           log.to_csv(index=False).encode("utf-8-sig"), "kalimera_payment_checks.csv", key="dl_log")


if PAGE == "data":
    title(L("Connected accounts", "Συνδεδεμένοι λογαριασμοί"),
          L("Where Kalimera gets its numbers: your bank, Jinius and demo data.",
            "Από πού παίρνει τα στοιχεία το Kalimera: τράπεζα, Jinius και δεδομένα demo."))
    with st.container(border=True):
        st.markdown(f"<div class='k-box-h'>🧾 {L('Your accounting system (ERP)', 'Το λογιστικό σας σύστημα (ERP)')}</div>",
                    unsafe_allow_html=True)
        st.caption(L("Customers, suppliers and open invoices that are not in Jinius come from your accounting system. "
                     "Kalimera checks them against real bank movements before they count in the forecast.",
                     "Πελάτες, προμηθευτές και ανοιχτά τιμολόγια που δεν είναι στο Jinius έρχονται από το λογιστικό σας "
                     "σύστημα. Το Kalimera τα ελέγχει με τις πραγματικές τραπεζικές κινήσεις πριν μπουν στην πρόβλεψη."))
        e1, e2 = st.columns(2, gap="medium")
        with e1:
            st.markdown("**" + L("Option 1: connect your ERP", "Επιλογή 1: σύνδεση ERP") + "**")
            erp = st.selectbox(L("System", "Σύστημα"), ["SoftOne", "Entersoft", "Pylon (Epsilon)", "SAP Business One",
                                                       "Xero", "QuickBooks"], key="erp_sys")
            if st.button(L("Connect (demo)", "Σύνδεση (demo)"), key="erp_connect"):
                st.session_state.erp_on = erp
            if st.session_state.get("erp_on"):
                st.success(L(f"Connected to {st.session_state.erp_on} (demo). Imported "
                             f"{len(tables['customers'])} customers, {len(tables['suppliers'])} suppliers, "
                             f"{len(tables['sales_invoices'])} sales and {len(tables['purchase_invoices'])} supplier "
                             f"invoices. Read-only, with your consent.",
                             f"Συνδέθηκε με {st.session_state.erp_on} (demo). Εισήχθησαν {len(tables['customers'])} "
                             f"πελάτες, {len(tables['suppliers'])} προμηθευτές, {len(tables['sales_invoices'])} "
                             f"τιμολόγια πωλήσεων και {len(tables['purchase_invoices'])} τιμολόγια προμηθευτών. "
                             f"Μόνο ανάγνωση, με τη συγκατάθεσή σας."))
        with e2:
            st.markdown("**" + L("Option 2: upload an export (CSV or Excel)", "Επιλογή 2: ανέβασμα αρχείου (CSV ή Excel)") + "**")
            up = st.file_uploader(L("Invoices, customers or suppliers", "Τιμολόγια, πελάτες ή προμηθευτές"),
                                  type=["csv", "xlsx"], key="erp_file")
            st.download_button(L("Download a sample export", "Λήψη δείγματος αρχείου"),
                               tables["sales_invoices"].head(50).to_csv(index=False).encode(),
                               "kyriakou_sales_invoices_sample.csv", key="erp_sample")
            if up is not None:
                try:
                    df_up = pd.read_csv(up) if up.name.lower().endswith(".csv") else pd.read_excel(up)
                    st.success(L(f"Read {len(df_up)} rows, {len(df_up.columns)} columns. Mapped to Kalimera's "
                                 "standard tables.", f"Διαβάστηκαν {len(df_up)} γραμμές, {len(df_up.columns)} "
                                 "στήλες. Αντιστοιχίστηκαν στους πίνακες του Kalimera."))
                    st.dataframe(df_up.head(8), hide_index=True, **WIDE)
                except Exception as e:
                    st.error(L(f"Could not read the file: {e}", f"Δεν ήταν δυνατή η ανάγνωση: {e}"))
        st.caption(L("Trust order: bank transactions (money that moved) → Jinius invoices approved by both sides → "
                     "ERP data, checked against the bank.",
                     "Σειρά εμπιστοσύνης: τραπεζικές κινήσεις → τιμολόγια Jinius εγκεκριμένα και από τις δύο πλευρές → "
                     "δεδομένα ERP, ελεγμένα με την τράπεζα."))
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
.st-key-card_cash, .st-key-card_safe, .st-key-card_owed {min-height: 400px;}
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
    st.caption(L("Numbers come from your forecast and checks. The AI only explains them.", "Οι αριθμοί προέρχονται από την πρόβλεψη και τους ελέγχους. Η AI μόνο τους εξηγεί."))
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
        typed = f1.text_input("Question", placeholder=L("Ask a question…", "Κάντε μια ερώτηση…"), label_visibility="collapsed")
        sent = f2.form_submit_button("➤")
    question = clicked or (typed if sent and typed.strip() else None)

    if question:
        with box:
            st.chat_message("user").markdown(question)
            with st.chat_message("assistant"):
                with st.spinner(L("Checking your numbers…", "Ελέγχω τους αριθμούς σας…")):
                    try:
                        answer, st.session_state.history, used = ask(
                            question, st.session_state.history, Engine(tables), language=LANG)
                    except Exception as e:          # show the problem instead of crashing the app
                        answer, used = f"Sorry, the AI service failed: {e}", []
                st.markdown(answer)
                if used:
                    st.caption("Checked: " + ", ".join(sorted(set(used))).replace("_", " "))
        st.session_state.chat += [("user", question), ("assistant", answer)]
    if st.session_state.chat and st.button(L("Clear chat", "Καθαρισμός"), key="clear_chat"):
        st.session_state.chat, st.session_state.history = [], []
        st.rerun()


with st.container(key="copilot_bubble"):
    with st.popover("☕ Ask Kalimera"):
        copilot_panel()

