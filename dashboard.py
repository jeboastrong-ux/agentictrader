import streamlit as st
import pandas as pd
from datetime import datetime, timezone
from spy_agent.config import load_config
from spy_agent.data import demo_candles, load_csv
from spy_agent.indicators import enrich, evaluate
from spy_agent.store import trades, events
from spy_agent.risk import snapshot
from spy_agent.paper import open_paper_trade, update_mark, close_trade

st.set_page_config(page_title="SPY 0DTE Paper Agent", layout="wide")
cfg = load_config()
st.title("SPY 0DTE Trading Agent")
st.error("PAPER TRADING ONLY · NO BROKER CONNECTION · NO LIVE ORDERS")
st.caption("Virtual account only. ChatGPT does not keep this Python app running in the background; run the dashboard process locally or on your own host.")

uploaded = st.file_uploader("Optional 1-minute SPY candle CSV", type=["csv"])
try:
    candles = load_csv(uploaded) if uploaded else demo_candles(cfg)
    signal = evaluate(enrich(candles, cfg), cfg)
    data_label = "USER-SUPPLIED CSV · NOT INDEPENDENTLY VERIFIED" if uploaded else "SYNTHETIC DEMO DATA · NOT MARKET DATA"
except Exception as exc:
    st.error(f"Could not load candle data: {exc}")
    st.stop()

snap = snapshot(datetime.now(timezone.utc), cfg)
st.caption(f"Data quality: {data_label}")

st.subheader("Virtual account")
a, b, c, d, e = st.columns(5)
a.metric("Virtual equity", f"${snap['equity']:,.2f}", f"${snap['equity'] - snap['starting_balance']:+,.2f}")
b.metric("Buying power", f"${snap['buying_power']:,.2f}")
c.metric("Today's P/L", f"${snap['daily_pnl']:+,.2f}")
d.metric("Trades today", snap["trades"], f"{cfg['risk']['max_trades_per_day']} max")
e.metric("Open positions", snap["open_positions"], f"{cfg['risk']['max_open_positions']} max")
st.caption(f"Starting virtual balance: ${snap['starting_balance']:,.2f} · Daily loss halt: -${cfg['risk']['max_daily_loss']:.2f} · Per-trade planned risk cap: ${cfg['risk']['max_planned_loss_per_trade']:.2f}")

st.subheader("Market and strategy snapshot")
x, y, z = st.columns(3)
x.metric("SPY signal", signal.get("direction", "FLAT"), f"{signal.get('score', 0)}/5 checks")
y.metric("Opening-range high", f"${signal['opening_range_high']:.2f}" if signal.get("opening_range_high") is not None else "Unavailable")
z.metric("Opening-range low", f"${signal['opening_range_low']:.2f}" if signal.get("opening_range_low") is not None else "Unavailable")
st.json(signal)
st.caption("The 15-minute opening range uses 09:30–09:44 ET candles. Signals are informational and do not submit orders.")

st.subheader("Paper execution")
st.info("Enter a user-supplied or simulated option premium. This version does not retrieve live option quotes, identify a verified contract, or execute automatically from the signal.")
with st.form("paper_entry"):
    side = st.selectbox("Long option side", ["CALL", "PUT"])
    premium = st.number_input("Option premium per share ($)", min_value=0.01, value=0.10, step=0.01, format="%.2f")
    qty = st.number_input("Contracts", min_value=1, max_value=10, value=1, step=1)
    contract = st.text_input("0DTE contract label", "SPY-0DTE-DEMO")
    confirm = st.checkbox("I understand this is a simulated fill using a manually supplied premium.")
    submit = st.form_submit_button("Open simulated paper position", disabled=not confirm)
    if submit:
        ok, msg = open_paper_trade(cfg, side, premium, int(qty), contract)
        (st.success if ok else st.error)(msg)

open_trades = [t for t in trades() if t["status"] == "OPEN"]
if open_trades:
    st.subheader("Manage open virtual positions")
    for t in open_trades:
        with st.expander(f"Trade #{t['id']} · {t['side']} · {t['contract']} · entry ${t['entry']:.2f}"):
            st.write(f"Quantity: {t['quantity']} · Stop: ${t['stop']:.2f} · Target: ${t['target']:.2f} · Current mark: ${t['mark']:.2f}")
            mark = st.number_input("New simulated option premium", min_value=0.00, value=float(t["mark"]), step=0.01, key=f"m{t['id']}")
            col1, col2 = st.columns(2)
            if col1.button("Update mark / check stop and target", key=f"u{t['id']}"):
                ok, msg = update_mark(t["id"], mark, cfg)
                (st.success if ok else st.error)(msg)
            if col2.button("Close simulated position", key=f"x{t['id']}"):
                ok, msg = close_trade(t["id"], mark, cfg)
                (st.success if ok else st.error)(msg)

st.subheader("Trade history")
hist = trades()
st.dataframe(pd.DataFrame(hist), use_container_width=True, hide_index=True) if hist else st.info("No trades recorded yet.")
st.subheader("Audit log")
ev = events()
st.dataframe(pd.DataFrame(ev), use_container_width=True, hide_index=True) if ev else st.info("No audit events recorded yet.")
