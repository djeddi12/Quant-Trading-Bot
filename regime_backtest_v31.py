"""
REGIME BACKTEST — V3.1 STABILIZED
=================================

Re-runs the regime-conditioned strategies experiment (Experiment 12) but
using V3.1 STABILIZED regimes instead of raw V3.0. Compares to buy&hold.

To avoid test-set overfitting, a SINGLE generic stabilization config is
used (not the per-file selected one). We use the mid-grid point
confirmation=4, margin=15, min_duration=5, which is a balanced,
non-optimized choice. Calibration is NOT applied to the trade signal
(we trade on the stabilized regime label, not confidence).

See regime_backtest.py for the strategy definitions (reused here).
"""

import argparse
import glob
import json
import os
import datetime as dt

import numpy as np
import pandas as pd

from quant_engine_v31 import QuantEngineV31

# generic, non-test-optimized config
V31_PARAMS = {"confirmation": 4, "margin": 15, "min_duration": 5}

FEE = 0.0005
SLIPPAGE = 0.0002
MIN_HISTORY = 200
STEP = 4


def load_csv(path):
    df = pd.read_csv(path)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def get_v31_regimes(df, params=V31_PARAMS, step=STEP):
    out = [None] * len(df)
    last = None
    eng = QuantEngineV31(params=params)
    for T in range(MIN_HISTORY, len(df)):
        if (T - MIN_HISTORY) % step == 0:
            w = df.iloc[: T + 1].reset_index(drop=True)
            try:
                f = eng.step(w)
                last = f["regime"]
            except Exception:
                last = None
        out[T] = last
    return out


def _returns_from_signal(closes, signal, fee=FEE, slip=SLIPPAGE):
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    pos = 0
    strat_ret = np.zeros(n)
    entry_cost = fee + slip
    for t in range(1, n):
        target = signal[t - 1]
        if target == 1 and pos == 0:
            pos = 1
            strat_ret[t] -= entry_cost
        elif target == 0 and pos == 1:
            pos = 0
            strat_ret[t] -= entry_cost
        if pos == 1:
            strat_ret[t] += (closes[t] / closes[t - 1] - 1.0)
    return strat_ret


def _pnl_stats(strat_ret):
    rets = strat_ret[1:]
    rets = rets[~np.isnan(rets)]
    if len(rets) == 0:
        return {}
    total = float(np.prod(1 + rets) - 1.0)
    mean = rets.mean()
    std = rets.std()
    downside = rets[rets < 0]
    dstd = downside.std() if len(downside) > 0 else 1e-9
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    sortino = float(mean / dstd * np.sqrt(252)) if dstd > 0 else 0.0
    eq = np.cumprod(1 + rets)
    peak = np.maximum.accumulate(eq)
    max_dd = float((eq / peak - 1.0).min())
    wins = rets[rets > 0]
    losses = rets[rets < 0]
    win_rate = float(len(wins) / (len(wins) + len(losses))) if (len(wins) + len(losses)) > 0 else 0.0
    gross_win = wins.sum()
    gross_loss = -losses.sum()
    pf = float(gross_win / gross_loss) if gross_loss > 0 else (float('inf') if gross_win > 0 else 0.0)
    return {
        "total_return": round(total, 4),
        "sharpe": round(sharpe, 3) if np.isfinite(sharpe) else 0.0,
        "sortino": round(sortino, 3) if np.isfinite(sortino) else 0.0,
        "max_drawdown": round(max_dd, 4),
        "profit_factor": round(pf, 3) if pf != float('inf') else "inf",
        "expectancy": round(float(mean), 6),
        "win_rate": round(win_rate, 3),
        "n_periods": int(len(rets)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    args = ap.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    files = [args.file] if args.file else sorted(glob.glob(os.path.join(here, "data", "*.csv")))

    results = {}
    for f in files:
        df = load_csv(f)
        closes = df["close"].to_numpy(dtype=float)
        regimes = get_v31_regimes(df)
        buyhold = [1] * len(df)
        strat_defs = {
            "buy_and_hold": buyhold,
            "trend_following": [1 if r == "TRENDING" else 0 for r in regimes],
            "mean_reversion": [1 if r == "RANGING" else 0 for r in regimes],
            "breakout_cont": [1 if r == "BREAKOUT" else 0 for r in regimes],
            "reversal_strat": [1 if r == "REVERSAL" else 0 for r in regimes],
            "hv_risk_off": [0 if r == "HIGH_VOLATILITY" else 1 for r in regimes],
        }
        file_res = {name: _pnl_stats(_returns_from_signal(closes, sig))
                    for name, sig in strat_defs.items()}
        results[os.path.basename(f)] = {"n_candles": len(df), "strategies": file_res}
        print(f"\n=== {os.path.basename(f)} ({len(df)} candles, V3.1 params={V31_PARAMS}) ===")
        for name, st in file_res.items():
            print(f"  {name:16} ret={st.get('total_return')} sharpe={st.get('sharpe')} "
                  f"maxDD={st.get('max_drawdown')} PF={st.get('profit_factor')} win={st.get('win_rate')}")

    with open("regime_backtest_v31_report.json", "w") as fp:
        json.dump({"generated_utc": dt.datetime.utcnow().isoformat(),
                   "config": {"v31_params": V31_PARAMS, "fee": FEE, "slippage": SLIPPAGE},
                   "files": results}, fp, indent=2, default=str)
    print("\nWrote regime_backtest_v31_report.json")


if __name__ == "__main__":
    main()
