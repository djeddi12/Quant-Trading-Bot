"""
REGIME BACKTEST (separate from classifier validation)
=====================================================

The regime CLASSIFIER does not generate entries. This module tests whether
SIMPLE, well-known strategies CONDITIONED ON the engine's regime output
beat naive baselines on real data. The classifier is used ONLY as a regime
FEATURE (read-only); it is never retrained/optimized here.

Strategies (all long-only, per-candle signals on close-to-close):
  * buy_and_hold      : hold the asset entire period
  * always_on         : always long (same as buy&hold baseline)
  * trend_following   : long when regime==TRENDING else flat
  * mean_reversion    : long when regime==RANGING else flat
  * breakout_cont     : long when regime==BREAKOUT else flat
  * reversal_strat    : long when regime==REVERSAL else flat
  * hv_risk_off       : flat when regime==HIGH_VOLATILITY, else long

Costs modelled: fee + slippage per round-trip, fixed position sizing (1 unit).
No parameter is optimized on this dataset (defaults only).

Metrics: total return, Sharpe, Sortino, max drawdown, profit factor,
expectancy (per-trade), win rate, trade count.
"""

import argparse
import json
import glob
import os
import datetime as dt

import numpy as np
import pandas as pd

from quant_engine import QuantEngine


FEE = 0.0005          # 5 bps per side
SLIPPAGE = 0.0002     # 2 bps per side
MIN_HISTORY = 200


def load_csv(path):
    df = pd.read_csv(path)
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


def get_regimes(df, step=4):
    """Return list of regime per candle (None before MIN_HISTORY).

    We evaluate the engine every `step` candles and forward-fill the
    regime to the skipped candles (a real-time system would re-check on
    each bar anyway; this just bounds runtime for the backtest)."""
    out = [None] * len(df)
    last = None
    for T in range(MIN_HISTORY, len(df)):
        if (T - MIN_HISTORY) % step == 0:
            w = df.iloc[: T + 1].reset_index(drop=True)
            try:
                f = QuantEngine(w).generate_features()
                last = f["regime"]
            except Exception:
                last = None
        out[T] = last
    return out


def _returns_from_signal(closes, signal, fee=FEE, slip=SLIPPAGE):
    """signal[t] = 1 means hold long during [t, t+1]; 0 = flat.
    Trades incur fee+slippage on entry and exit."""
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    pos = 0          # current position 0/1
    strat_ret = np.zeros(n)
    entry_cost = fee + slip
    for t in range(1, n):
        target = signal[t - 1]  # decision made at t-1 using close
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
    rets = strat_ret[1:]  # drop first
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
    # drawdown on equity curve
    eq = np.cumprod(1 + rets)
    peak = np.maximum.accumulate(eq)
    dd = (eq / peak - 1.0)
    max_dd = float(dd.min())
    # trade-level stats: split into flat/long segments
    # approximate per-trade PnL using sign changes of position proxy
    wins = rets[rets > 0]
    losses = rets[rets < 0]
    win_rate = float(len(wins) / (len(wins) + len(losses))) if (len(wins) + len(losses)) > 0 else 0.0
    gross_win = wins.sum()
    gross_loss = -losses.sum()
    profit_factor = float(gross_win / gross_loss) if gross_loss > 0 else (float('inf') if gross_win > 0 else 0.0)
    expectancy = float(mean)
    return {
        "total_return": round(total, 4),
        "sharpe": round_sharpe(sharpe),
        "sortino": round_sharpe(sortino),
        "max_drawdown": round(max_dd, 4),
        "profit_factor": round(profit_factor, 3) if profit_factor != float('inf') else "inf",
        "expectancy": round(expectancy, 6),
        "win_rate": round(win_rate, 3),
        "n_periods": int(len(rets)),
    }


def round_sharpe(x):
    if not np.isfinite(x):
        return 0.0
    return round(x, 3)


def signals_from_regimes(regimes, on_regime):
    sig = []
    for r in regimes:
        sig.append(1 if r == on_regime else 0)
    return sig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--file")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    files = []
    if args.file:
        files = [args.file]
    else:
        files = sorted(glob.glob(os.path.join(here, "data", "*.csv")))

    results = {}
    for f in files:
        df = load_csv(f)
        closes = df["close"].to_numpy(dtype=float)
        regimes = get_regimes(df)
        # align: signal[t] uses regime available at t
        buyhold = [1] * len(df)
        strat_defs = {
            "buy_and_hold": buyhold,
            "trend_following": signals_from_regimes(regimes, "TRENDING"),
            "mean_reversion": signals_from_regimes(regimes, "RANGING"),
            "breakout_cont": signals_from_regimes(regimes, "BREAKOUT"),
            "reversal_strat": signals_from_regimes(regimes, "REVERSAL"),
            "hv_risk_off": [0 if r == "HIGH_VOLATILITY" else 1 for r in regimes],
        }
        file_res = {}
        for name, sig in strat_defs.items():
            sr = _returns_from_signal(closes, sig)
            file_res[name] = _pnl_stats(sr)
        results[os.path.basename(f)] = {
            "n_candles": len(df),
            "strategies": file_res,
        }
        # print
        print(f"\n=== {os.path.basename(f)} ({len(df)} candles) ===")
        for name, st in file_res.items():
            print(f"  {name:16} ret={st.get('total_return')} "
                  f"sharpe={st.get('sharpe')} sortino={st.get('sortino')} "
                  f"maxDD={st.get('max_drawdown')} PF={st.get('profit_factor')} "
                  f"win={st.get('win_rate')}")

    out = {
        "generated_utc": dt.datetime.utcnow().isoformat(),
        "config": {"fee": FEE, "slippage": SLIPPAGE, "min_history": MIN_HISTORY},
        "files": results,
    }
    with open("regime_backtest_report.json", "w") as fp:
        json.dump(out, fp, indent=2, default=str)
    print("\nWrote regime_backtest_report.json")


if __name__ == "__main__":
    main()
