"""
WhatsApp-style simulator for the Gramik trading bot.

Run:  streamlit run app.py

Two phones side by side (e.g. a vendor and a buyer), so a deal shows up on both.
Sidebar: the live rate board, confirmed deals, and settings.
"""

import os

import streamlit as st

# Hosted on Streamlit Community Cloud: settings come from the app's private "Secrets" box.
# They must be in the environment BEFORE the gramik modules load their config.
try:
    for _key in ("GEMINI_API_KEY", "GEMINI_MODEL", "LLM_DAILY_LIMIT"):
        if _key in st.secrets:
            os.environ.setdefault(_key, str(st.secrets[_key]))
except Exception:            # no secrets file when running locally: .env is used instead
    pass
os.environ.setdefault("LLM_DAILY_LIMIT", "500")   # cost guard: ~Rs 11/day at most, then rules only
os.environ.setdefault("LLM_RETRIES", "1")         # don't keep a visitor waiting on rate limits

from gramik import config, llm_parser  # noqa: E402  (must come after the settings above)
from gramik.board import RateBoard  # noqa: E402
from gramik.bot import TradingBot  # noqa: E402
from gramik.demo import DEMO_USERS, seed  # noqa: E402

st.set_page_config(page_title="Gramik Trading Bot", page_icon="🌾", layout="wide")

QUICK_REPLIES = {
    "en": ("Yes", "No"),
    "hinglish": ("Haan", "Nahi"),
    "hi": ("हाँ", "नहीं"),
}
EXAMPLES = [
    "DAP 1350 me 200 bag hai, Barabanki",
    "DAP ka rate ab 1340 kar do",
    "250 bag DAP chahiye lucknow",
    "Ayodhya me 200 bori urea chahiye",
    "urea ka rate kya hai",
    "यूरिया 6 रुपये किलो, 300 बोरी",
    "DAP khatam, hata do",
]


def new_bot(mode):
    return TradingBot(seed(RateBoard()), parser_mode=mode)


def md_table(headers, rows):
    """Plain markdown table (no pandas needed)."""
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


if "bot" not in st.session_state:
    st.session_state.bot = new_bot("hybrid")
bot = st.session_state.bot


def send(user, text):
    bot.handle(user, text)
    st.rerun()


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("🌾 Gramik rate board")
    mode = st.radio("Parser", ["hybrid", "rules"], horizontal=True,
                    help="hybrid = rules first, Gemini when unsure. rules = no AI at all.")
    bot.parser_mode = mode
    show_parsed = st.checkbox("Show what the bot understood", value=False)
    if config.GEMINI_API_KEY:
        st.caption(f"Gemini calls today: {llm_parser.calls_today()} / {config.LLM_DAILY_LIMIT or '∞'}"
                   " (after the limit: rules only)")
    else:
        st.caption("No Gemini key: running on rules only.")
    if st.button("🔄 Reset demo"):
        st.session_state.bot = new_bot(mode)
        st.rerun()

    rows = sorted(bot.board.listings(), key=lambda r: (r["cluster"], r["product"], r["price"]))
    if rows:
        st.markdown(md_table(
            ["Cluster", "Product", "Vendor", "District", "₹/bag", "Bags"],
            [(r["cluster"], r["product"], r["vendor"] + (" ⚠️" if r["flag"] else ""), r["district"],
              f"{r['price']:g}", r["stock"]) for r in rows]))
        for r in rows:
            if r["flag"]:
                st.caption(f"⚠️ {r['vendor']}: {r['flag']}")
    else:
        st.caption("Board is empty.")

    deals = bot.board.deals()
    st.subheader(f"Deals ({len(deals)})")
    if deals:
        st.markdown(md_table(["Order", "Buyer", "Vendor", "Product", "Bags", "₹/bag"],
                             [(d["order_id"], d["buyer"], d["vendor"], d["product"], d["qty"],
                               f"{d['price']:g}") for d in deals]))

    st.caption("Example messages:\n\n" + "\n\n".join(f"• {e}" for e in EXAMPLES))


# ------------------------------------------------------------------ phones
st.title("Gramik Trading Bot · WhatsApp simulator")
users = list(DEMO_USERS)
defaults = ["Ramesh Khad Bhandar", "Anil Kumar"]

for col, default, key in zip(st.columns(2), defaults, ("p1", "p2")):
    with col:
        user = st.selectbox("Phone", users, index=users.index(default), key=f"user_{key}",
                            format_func=lambda u: f"{u} · {DEMO_USERS[u]}")
        box = st.container(height=520, border=True)
        with box:
            for msg in bot.inbox[user][-40:]:
                role = "user" if msg["from"] == "user" else "assistant"
                with st.chat_message(role, avatar="🧑‍🌾" if role == "user" else "🤖"):
                    st.markdown(msg["text"].replace("\n", "  \n"))
                    if show_parsed and msg["parsed"]:
                        p = msg["parsed"]
                        items = "; ".join(f"{i['product']} price={i['price']} qty={i['qty']}" for i in p["items"])
                        st.caption(f"🔎 {p['intent']} · {items or '-'} · loc={p['location']} · "
                                   f"lang={p['lang']} · via {p['source']}"
                                   + (f" · issues: {', '.join(p['issues'])}" if p["issues"] else ""))

        # quick-reply buttons for whatever the bot is waiting for
        pending = bot.pending.get(user)
        if pending:
            lang = bot.lang.get(user, "hinglish")
            yes, no = QUICK_REPLIES.get(lang, QUICK_REPLIES["hinglish"])
            labels = ([str(n) for n in range(1, len(pending["choices"]) + 1)] if pending["type"] == "choose"
                      else [yes, no] if pending["type"] in ("confirm_listing", "confirm_order", "confirm_remove")
                      else [])
            if labels:
                for b, label in zip(st.columns(len(labels) + 2), labels):
                    if b.button(label, key=f"{key}_{label}", use_container_width=True):
                        send(user, label)

        text = st.chat_input(f"Message as {user}", key=f"input_{key}")
        if text:
            send(user, text)
