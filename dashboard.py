import streamlit as st
import sqlite3
import pandas as pd
import os
import json
from datetime import datetime

st.set_page_config(page_title="TradingBot Phase 19", layout="wide", page_icon="📊")

DB_DIR = os.path.dirname(os.path.abspath(__file__))
SPOT_DB = os.path.join(DB_DIR, "paper_trade_journal.sqlite")
FUTURES_DB = os.path.join(DB_DIR, "futures_trade_journal.sqlite")

TARGET_N = 30

def load_db(path):
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(path)
        df = pd.read_sql_query("SELECT * FROM signal_journal ORDER BY timestamp DESC", conn)
        conn.close()
        return df
    except Exception:
        return pd.DataFrame()

def parse_reject_reason(reason):
    if not reason or not isinstance(reason, str):
        return {}
    if "|diag=" in reason:
        try:
            diag_str = reason.split("|diag=")[1]
            return json.loads(diag_str)
        except Exception:
            pass
    return {}

# --- HEADER ---
st.title("TradingBot - Phase 19 Live Dashboard")
st.caption(f"Last refresh: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

# --- LOAD DATA ---
spot_df = load_db(SPOT_DB)
futures_df = load_db(FUTURES_DB)

spot_exec = spot_df[spot_df["execution_approved"] == 1] if len(spot_df) > 0 else pd.DataFrame()
futures_exec = futures_df[futures_df["execution_approved"] == 1] if len(futures_df) > 0 else pd.DataFrame()

total_exec = len(spot_exec) + len(futures_exec)
total_all = len(spot_df) + len(futures_df)

# --- STATUS BOARD ---
st.markdown("---")
st.subheader("System Status")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Executed Trades", f"{total_exec} / {TARGET_N}", f"{TARGET_N - total_exec} remaining")
col2.metric("Spot Signals", len(spot_df), f"{len(spot_exec)} executed")
col3.metric("Futures Signals", len(futures_df), f"{len(futures_exec)} executed")
col4.metric("Total Signals", total_all)

# --- PROGRESS BAR ---
progress = min(total_exec / TARGET_N, 1.0)
st.progress(progress, text=f"Phase 19 Progress: {total_exec}/{TARGET_N} trades ({progress*100:.0f}%)")

# --- PHASE 19 CHECKLIST ---
st.markdown("---")
st.subheader("Phase 19 Acceptance Criteria")

checklist = {
    "Signal Stability": "PASS",
    "Risk Control": "PASS",
    "Exchange Compliance": "PASS",
    "Execution Stress": "PASS",
    "Crash Recovery": "FAIL",
    "Profitability": "UNKNOWN",
    "Sample Size": f"{total_exec} / {TARGET_N}",
    "Parameter Changes": "BLOCKED",
    "Strategy Changes": "BLOCKED",
    "Live Trading": "BLOCKED",
}

cols = st.columns(5)
for i, (k, v) in enumerate(checklist.items()):
    col = cols[i % 5]
    if v == "PASS":
        col.success(f"{k}: {v}")
    elif v == "FAIL":
        col.error(f"{k}: {v}")
    elif v == "BLOCKED":
        col.warning(f"{k}: {v}")
    else:
        col.info(f"{k}: {v}")

# --- SPOT TRADES TABLE ---
st.markdown("---")
st.subheader("Spot (Paper) - Recent Signals")

if len(spot_df) > 0:
    display_cols = [c for c in ["timestamp", "symbol", "timeframe", "adaptive_regime", "signal",
                                 "risk_approved", "execution_approved", "reject_reason",
                                 "price_at_signal", "bid", "ask", "spread_bps",
                                 "expected_cost_bps", "simulated_fill"] if c in spot_df.columns]
    st.dataframe(spot_df[display_cols].head(50), use_container_width=True, height=300)
else:
    st.info("No Spot data yet.")

# --- FUTURES TRADES TABLE ---
st.markdown("---")
st.subheader("Futures (Demo) - Recent Signals")

if len(futures_df) > 0:
    display_cols = [c for c in ["timestamp", "symbol", "timeframe", "adaptive_regime", "signal",
                                 "risk_approved", "execution_approved", "reject_reason",
                                 "price_at_signal", "bid", "ask", "spread_bps",
                                 "expected_cost_bps", "simulated_fill"] if c in futures_df.columns]
    st.dataframe(futures_df[display_cols].head(50), use_container_width=True, height=300)
else:
    st.info("No Futures data yet.")

# --- EXECUTION DIAGNOSTICS ---
st.markdown("---")
st.subheader("Execution Diagnostics (from reject_reason)")

all_exec = pd.concat([spot_exec, futures_exec], ignore_index=True) if (len(spot_exec) + len(futures_exec)) > 0 else pd.DataFrame()

if len(all_exec) > 0:
    diag_rows = []
    for _, row in all_exec.iterrows():
        d = parse_reject_reason(row.get("reject_reason", ""))
        diag_rows.append({
            "timestamp": row.get("timestamp", ""),
            "symbol": row.get("symbol", ""),
            "signal": row.get("signal", ""),
            "latency_ms": d.get("latency", "N/A"),
            "offset_ms": d.get("offset", "N/A"),
            "recvWindow": d.get("recv", "N/A"),
            "qty": d.get("qty", "N/A"),
            "status": row.get("reject_reason", "")[:60],
        })
    diag_df = pd.DataFrame(diag_rows)
    st.dataframe(diag_df, use_container_width=True, height=250)
else:
    st.info("No executed trades to show diagnostics for.")

# --- REGIME DISTRIBUTION ---
st.markdown("---")
st.subheader("Regime Distribution")

all_signals = pd.concat([spot_df, futures_df], ignore_index=True) if total_all > 0 else pd.DataFrame()
if len(all_signals) > 0 and "adaptive_regime" in all_signals.columns:
    regime_counts = all_signals["adaptive_regime"].value_counts()
    st.bar_chart(regime_counts)

# --- FOOTER ---
st.markdown("---")
st.caption("Phase 19 Dashboard | Read-only | QuantEngine & Adaptive FROZEN | No parameter changes allowed")
