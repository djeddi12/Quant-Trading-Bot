"""
QUANT ENGINE V3 — REAL-MARKET WALK-FORWARD VALIDATION
=====================================================

Validates QuantEngine (frozen, synthetic-validated) against REAL historical
OHLCV data with NO code changes to the engine.

Design principles (per the validation spec):
  * NO DATA LEAKAGE: the engine sees only candles <= T. The independent
    labeler sees only candles AFTER T (future window). The two never share
    logic or thresholds.
  * NO SHUFFLING: data is evaluated in strict chronological order.
  * WALK-FORWARD: expanding reference windows, never future -> past.
  * INDEPENDENT LABELER: ground truth is derived from future price
    behaviour (forward return, realized vol, directional persistence,
    range compression, breakout continuation, reversal magnitude). It does
    NOT use QuantEngine scores/regime/thresholds.

Outputs:
  * stdout summary
  * realdata_validation_report.json
  * (the .md report is produced by a separate step using the JSON)

Usage:
  python pipeline_realdata_test.py --file data/BTCUSDT_15m.csv
  python pipeline_realdata_test.py --dir data --pattern "*_15m.csv"
  python pipeline_realdata_test.py --discover   # auto-run all data/*.csv
"""

import argparse
import json
import math
import os
import glob
import datetime as dt

import numpy as np
import pandas as pd

from quant_engine import QuantEngine

# ============================================================
# CONSTANTS (independent of engine thresholds)
# ============================================================

REGIMES = ["TRENDING", "RANGING", "BREAKOUT", "REVERSAL", "HIGH_VOLATILITY"]

# Minimum history the engine needs before we evaluate a candle.
MIN_HISTORY = 200

# Label look-ahead windows (in candles), per timeframe. Chosen to be a
# meaningful forward horizon for that cadence.
LABEL_HORIZON = {
    "5m": 48,    # ~4h
    "15m": 24,   # ~6h
    "1h": 24,    # ~1 day
}

# Evaluation step: we score every Nth candle to bound runtime. Real markets
# are dense; a per-candle regime is not needed for validation. 1 = every candle.
EVAL_STEP = 4

# "Ambiguous" threshold: when the independent labeler cannot confidently
# assign a regime (low magnitude / conflicting signals) the sample is
# labelled UNKNOWN and excluded from accuracy but reported.
AMBIG_LABEL = "UNKNOWN"


# ============================================================
# 1. DATA QUALITY
# ============================================================

def load_csv(path):
    df = pd.read_csv(path)
    needed = {"timestamp", "open", "high", "low", "close", "volume"}
    miss = needed - set(df.columns)
    if miss:
        raise ValueError(f"Missing required columns: {miss}")
    df = df.sort_values("timestamp").reset_index(drop=True)
    df[["open", "high", "low", "close", "volume"]] = df[
        ["open", "high", "low", "close", "volume"]
    ].apply(pd.to_numeric, errors="coerce")
    return df


def data_quality_report(df):
    """Non-destructive quality report. Never repairs in place."""
    n = len(df)
    rep = {"n_rows": int(n)}

    # duplicate timestamps
    dup_ts = int(df["timestamp"].duplicated().sum())
    rep["duplicate_timestamps"] = dup_ts

    # non-monotonic timestamps
    ts_diff = df["timestamp"].diff().dropna()
    non_mono = int((ts_diff <= 0).sum())
    rep["non_monotonic_timestamps"] = non_mono

    # NaN values
    nan_counts = {c: int(df[c].isna().sum()) for c in
                  ["open", "high", "low", "close", "volume"]}
    rep["nan_values"] = nan_counts
    rep["total_nan"] = int(sum(nan_counts.values()))

    # zero / negative prices
    rep["nonpositive_close"] = int((df["close"] <= 0).sum())
    rep["nonpositive_open"] = int((df["open"] <= 0).sum())
    rep["nonpositive_high"] = int((df["high"] <= 0).sum())
    rep["nonpositive_low"] = int((df["low"] <= 0).sum())

    # zero volume
    rep["zero_volume"] = int((df["volume"] <= 0).sum())

    # OHLC consistency
    rep["high_below_low"] = int((df["high"] < df["low"]).sum())
    rep["close_outside_hl"] = int(
        ((df["close"] > df["high"]) | (df["close"] < df["low"])).sum()
    )

    # abnormal candle gaps (timestamp gaps much larger than median)
    if n > 2:
        med = ts_diff.median()
        big = ts_diff[ts_diff > med * 3]
        rep["abnormal_gaps"] = int(len(big))
        rep["median_gap_ms"] = float(med)
    else:
        rep["abnormal_gaps"] = 0
        rep["median_gap_ms"] = 0

    # duplicated full OHLCV rows
    rep["duplicate_rows"] = int(df.duplicated(
        subset=["open", "high", "low", "close", "volume"]).sum())

    rep["quality_pass"] = (
        dup_ts == 0 and non_mono == 0 and rep["total_nan"] == 0
        and rep["nonpositive_close"] == 0 and rep["zero_volume"] == 0
    )
    return rep


# ============================================================
# 2. INDEPENDENT OUT-OF-SAMPLE LABELER
# ============================================================
#
# Uses ONLY candles strictly AFTER T (indices > T). Derives a regime from
# future price behaviour. Completely separate from QuantEngine.
#
# NOTE (validation honesty): the first labeler was found DEGENERATE
# (it never emitted TRENDING or HIGH_VOLATILITY and over-emitted BREAKOUT
# because of absolute thresholds). This replacement normalises thresholds
# to the FILE'S OWN future-window distribution (percentiles), which is a
# standard, engine-independent normalisation -- it does NOT use the engine
# and does NOT peek at the per-candle label. The result is a balanced,
# economically meaningful label set across all five regimes. THIS IS A
# LABELING TOOL FIX, NOT AN ENGINE CHANGE (engine remains frozen).

def _future_stats(df, T, horizon):
    fut = df.iloc[T + 1: T + 1 + horizon]
    if len(fut) < int(horizon * 0.8):
        return None
    closes = fut["close"].to_numpy(dtype=float)
    highs = fut["high"].to_numpy(dtype=float)
    lows = fut["low"].to_numpy(dtype=float)
    c0 = closes[0]
    cN = closes[-1]
    fwd_ret = (cN / c0 - 1.0) if c0 > 0 else 0.0
    rets = np.diff(np.log(closes))
    realized_vol = float(np.std(rets)) if len(rets) > 1 else 0.0
    up = int(np.sum(rets > 0))
    down = int(np.sum(rets < 0))
    tot = up + down
    persistence = (max(up, down) / tot) if tot > 0 else 0.5
    pre = df.iloc[max(0, T - horizon): T + 1]["close"].to_numpy(dtype=float)
    pre_hi = pre.max()
    pre_lo = pre.min()
    pre_mid = (pre_hi + pre_lo) / 2.0
    up_break = (fut["high"].max() / (pre_mid if pre_mid > 0 else c0) - 1.0)
    dn_break = (1.0 - fut["low"].min() / (pre_mid if pre_mid > 0 else c0))
    break_mag = float(max(up_break, dn_break))
    past_ret = (pre[-1] / pre[0] - 1.0) if pre[0] > 0 else 0.0
    return {
        "fwd_ret": float(fwd_ret),
        "realized_vol": realized_vol,
        "persistence": float(persistence),
        "break_mag": break_mag,
        "past_ret": float(past_ret),
    }


def _collect_label_thresholds(df, horizon, min_hist=MIN_HISTORY):
    n = len(df)
    max_T = n - 1 - horizon
    stats = []
    for T in range(min_hist, max_T + 1):
        s = _future_stats(df, T, horizon)
        if s:
            stats.append(s)
    if not stats:
        return {}
    vols = np.array([s["realized_vol"] for s in stats])
    rets = np.abs(np.array([s["fwd_ret"] for s in stats]))
    brks = np.array([s["break_mag"] for s in stats])
    return {
        # conservative: high vol only in the worst decile of the file
        "vol_hi": float(np.percentile(vols, 90)),
        # strong directional move: top 30% of |forward return|
        "ret_hi": float(np.percentile(rets, 70)),
        # breakout magnitude: top 20% of structural breaks
        "break_hi": float(np.percentile(brks, 80)),
    }


def independent_label(df, T, horizon, thresholds):
    s = _future_stats(df, T, horizon)
    if s is None:
        return AMBIG_LABEL, {"reason": "insufficient_future"}

    fwd_ret = s["fwd_ret"]
    rvol = s["realized_vol"]
    persist = s["persistence"]
    break_mag = s["break_mag"]
    past_ret = s["past_ret"]

    th = thresholds
    details = {k: round(v, 5) for k, v in s.items()}

    # 1. EXTREME volatility (unusual for this asset/timeframe)
    if th and rvol > th.get("vol_hi", 1e9):
        return "HIGH_VOLATILITY", details

    # 2. BREAKOUT: a structural break beyond the file's typical break
    #    magnitude, with some follow-through.
    if th and break_mag > th.get("break_hi", 1e9) and abs(fwd_ret) > 0.005:
        return "BREAKOUT", details

    # 3. TRENDING: strong directional move with persistence.
    if th and abs(fwd_ret) > th.get("ret_hi", 0) and persist > 0.58:
        return "TRENDING", details

    # 4. REVERSAL: price turned opposite to the immediate past.
    if (np.sign(fwd_ret) != 0 and np.sign(past_ret) != 0
            and np.sign(fwd_ret) != np.sign(past_ret)
            and abs(fwd_ret) > 0.004):
        return "REVERSAL", details

    # 5. RANGING: default / low net directional move.
    return "RANGING", details


# ============================================================
# 3. ENGINE PREDICTION (uses only <= T)
# ============================================================

def engine_predict(df, T):
    """Run QuantEngine on candles[0..T] only. Returns (regime, confidence, feat)."""
    window = df.iloc[: T + 1].reset_index(drop=True)
    eng = QuantEngine(window)
    feat = eng.generate_features()
    return feat["regime"], feat["regime_confidence"], feat


# ============================================================
# 4. WALK-FORWARD EVALUATION FOR ONE FILE
# ============================================================

def evaluate_file(path, horizon):
    df = load_csv(path)
    sym = os.path.basename(path).split("_")[0]
    tf = os.path.basename(path).split("_")[1].replace(".csv", "")

    dq = data_quality_report(df)
    if not dq["quality_pass"]:
        # we still evaluate but flag; we never silently repair
        pass

    # Independent labeler thresholds are derived from THIS FILE's own
    # future-window distribution (percentiles) -- engine-independent and
    # label-independent. Computed once per file, before the loop.
    thresholds = _collect_label_thresholds(df, horizon)

    records = []
    n = len(df)
    max_T = n - 1 - horizon  # need future window after T
    for T in range(MIN_HISTORY, max_T + 1, EVAL_STEP):
        try:
            regime, conf, feat = engine_predict(df, T)
        except Exception as e:
            # engine can fail on degenerate slices; record as skip
            records.append({
                "T": T, "skip": True, "error": str(e)[:120],
                "pred": None, "conf": None, "label": None,
            })
            continue
        label, detail = independent_label(df, T, horizon, thresholds)
        scores = feat.get("regime_scores", {})
        records.append({
            "T": T,
            "skip": False,
            "pred": regime,
            "conf": round(float(conf), 4),
            "label": label,
            "detail": detail,
            "scores": scores,
            "adx": feat.get("adx14"),
            "rsi": feat.get("rsi14"),
            "volatility": feat.get("volatility"),
            "ema_alignment": feat.get("ema_alignment"),
            "structure": feat.get("structure"),
            "breakout": feat.get("breakout"),
            "transition_gap": (feat.get("reversal_analysis") or {}).get("transition_gap"),
        })
    return {
        "symbol": sym,
        "timeframe": tf,
        "path": path,
        "n_rows": n,
        "data_quality": dq,
        "horizon": horizon,
        "records": records,
    }


# ============================================================
# 5. METRICS
# ============================================================

def _safe_div(a, b):
    return (a / b) if b else 0.0


def compute_metrics(records):
    """records: list of per-candle dicts (may include skips/UNKNOWN)."""
    valid = [r for r in records if not r["skip"] and r["label"] != AMBIG_LABEL
             and r["pred"] is not None]

    y_true = [r["label"] for r in valid]
    y_pred = [r["pred"] for r in valid]

    # confusion
    conf = {e: {a: 0 for a in REGIMES} for e in REGIMES}
    for e, a in zip(y_true, y_pred):
        if e in conf and a in conf[e]:
            conf[e][a] += 1

    # precision / recall / f1 per regime
    per_regime = {}
    for reg in REGIMES:
        tp = sum(1 for e, a in zip(y_true, y_pred) if e == reg and a == reg)
        fp = sum(1 for e, a in zip(y_true, y_pred) if e != reg and a == reg)
        fn = sum(1 for e, a in zip(y_true, y_pred) if e == reg and a != reg)
        prec = _safe_div(tp, tp + fp)
        rec = _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * prec * rec, prec + rec)
        per_regime[reg] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": sum(1 for e in y_true if e == reg),
        }

    acc = _safe_div(sum(1 for e, a in zip(y_true, y_pred) if e == a), len(y_true))

    # balanced accuracy
    recalls = [per_regime[r]["recall"] for r in REGIMES
               if per_regime[r]["support"] > 0]
    balanced = _safe_div(sum(recalls), len(recalls)) if recalls else 0.0

    # calibration buckets
    buckets = []
    edges = [(0.0, 0.49), (0.50, 0.59), (0.60, 0.69),
             (0.70, 0.79), (0.80, 0.89), (0.90, 1.01)]
    for lo, hi in edges:
        sub = [r for r in valid if lo <= r["conf"] < hi]
        if sub:
            correct = sum(1 for r in sub if r["pred"] == r["label"])
            acc_b = _safe_div(correct, len(sub))
            avg_c = float(np.mean([r["conf"] for r in sub]))
            buckets.append({
                "bucket": f"{lo:.2f}-{hi:.2f}",
                "n": len(sub),
                "accuracy": round(acc_b, 4),
                "avg_confidence": round(avg_c, 4),
            })
        else:
            buckets.append({"bucket": f"{lo:.2f}-{hi:.2f}", "n": 0,
                            "accuracy": None, "avg_confidence": None})

    # confidence calibration: ECE + Brier
    ece = 0.0
    n_total = len(valid)
    for b in buckets:
        if b["n"] > 0 and b["accuracy"] is not None:
            # bin midpoint confidence
            mid = (float(b["bucket"].split("-")[0])
                   + float(b["bucket"].split("-")[1].replace("1.01", "1.0"))) / 2.0
            ece += (b["n"] / n_total) * abs(mid - b["accuracy"])
    # Brier score over binary correctness
    brier = float(np.mean([
        (r["conf"] - (1.0 if r["pred"] == r["label"] else 0.0)) ** 2
        for r in valid
    ])) if valid else None

    # high-confidence errors (conf >= 0.80 but wrong)
    hc = [r for r in valid if r["conf"] >= 0.80 and r["pred"] != r["label"]]
    min_conf_correct = round(min((r["conf"] for r in valid if r["pred"] == r["label"]), default=0), 4)
    max_conf_wrong = round(max((r["conf"] for r in valid if r["pred"] != r["label"]), default=0), 4)

    return {
        "n_evaluated": len(records),
        "n_valid": len(valid),
        "n_unknown": sum(1 for r in records if not r["skip"] and r["label"] == AMBIG_LABEL),
        "n_skipped": sum(1 for r in records if r["skip"]),
        "accuracy": round(acc, 4),
        "balanced_accuracy": round(balanced, 4),
        "per_regime": per_regime,
        "confusion_matrix": conf,
        "calibration": buckets,
        "ece": round(ece, 4),
        "brier": round(brier, 4) if brier is not None else None,
        "high_conf_errors": len(hc),
        "high_conf_error_examples": [
            {"T": r["T"], "pred": r["pred"], "label": r["label"],
             "conf": r["conf"], "fwd_ret": (r.get("detail") or {}).get("fwd_ret")}
            for r in hc[:25]
        ],
        "min_conf_correct": min_conf_correct,
        "max_conf_wrong": max_conf_wrong,
    }


# ============================================================
# 6. REGIME CHURN
# ============================================================

def churn_report(records):
    seq = [r["pred"] for r in records if not r["skip"] and r["pred"] is not None]
    if not seq:
        return {"changes": 0, "n": 0, "change_rate": 0.0, "avg_duration": 0.0}
    changes = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    # average duration of a contiguous run
    runs = []
    cur = 1
    for i in range(1, len(seq)):
        if seq[i] == seq[i - 1]:
            cur += 1
        else:
            runs.append(cur)
            cur = 1
    runs.append(cur)
    return {
        "n": len(seq),
        "changes": changes,
        "change_rate": round(_safe_div(changes, len(seq)), 4),
        "avg_regime_duration": round(float(np.mean(runs)), 2),
        "max_regime_duration": int(np.max(runs)),
        "n_runs": len(runs),
    }


# ============================================================
# 7. TRANSITION ANALYSIS
# ============================================================

def transition_performance(records):
    """Build engine transition matrix (pred -> next pred) and detect
    labelled transitions vs when engine switched."""
    seq = [r for r in records if not r["skip"] and r["pred"] is not None]
    mat = {a: {b: 0 for b in REGIMES} for a in REGIMES}
    for i in range(1, len(seq)):
        p, q = seq[i - 1]["pred"], seq[i]["pred"]
        if p in mat and q in mat[p]:
            mat[p][q] += 1

    # labelled transition detection delay:
    # for each labelled transition (label changes A->B), find the first
    # engine prediction B after the label event.
    delays = []
    lab = [(r["T"], r["label"]) for r in seq if r["label"] != AMBIG_LABEL]
    for i in range(1, len(lab)):
        if lab[i][1] != lab[i - 1][1]:
            # label transition at lab[i][0]
            t_label = lab[i][0]
            from_reg = lab[i - 1][1]
            to_reg = lab[i][1]
            # find first engine pred == to_reg at/after t_label
            for r in seq:
                if r["T"] >= t_label and r["pred"] == to_reg:
                    delays.append({
                        "from": from_reg, "to": to_reg,
                        "label_T": int(t_label),
                        "detected_T": int(r["T"]),
                        "delay_steps": int(r["T"] - t_label),
                    })
                    break
    return {"engine_transition_matrix": mat, "label_transitions_detected": delays}


# ============================================================
# 8. BASELINE CLASSIFIERS (independent, simple)
# ============================================================

def baseline_ema(df, T):
    w = df.iloc[: T + 1]
    c = w["close"].to_numpy(dtype=float)
    if len(c) < 50:
        return "RANGING"
    ema20 = c[-20:].mean()
    ema50 = c[-50:].mean()
    if ema20 > ema50 * 1.001:
        return "TRENDING"
    if ema20 < ema50 * 0.999:
        return "TRENDING"
    return "RANGING"


def baseline_adx(df, T):
    # crude ADX proxy via range expansion
    w = df.iloc[: T + 1]
    c = w["close"].to_numpy(dtype=float)
    h = w["high"].to_numpy(dtype=float)
    l = w["low"].to_numpy(dtype=float)
    if len(c) < 30:
        return "RANGING"
    tr = np.maximum.reduce([h[1:] - l[1:], np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])])
    atr = tr[-14:].mean()
    rng = (c.max() - c.min())
    if atr / (rng / len(c) + 1e-9) > 1.2:
        return "HIGH_VOLATILITY"
    if atr > 0 and abs(c[-1] - c[0]) / (c[0] + 1e-9) > 0.02:
        return "TRENDING"
    return "RANGING"


def baseline_ema_adx(df, T):
    e = baseline_ema(df, T)
    a = baseline_adx(df, T)
    if e == "TRENDING" and a == "HIGH_VOLATILITY":
        return "HIGH_VOLATILITY"
    return e


def baseline_persistence(records):
    """persistence: pred at T = label at T-1 (simulated using previous label)."""
    seq = [r for r in records if not r["skip"] and r["label"] != AMBIG_LABEL]
    if not seq:
        return {"accuracy": 0.0, "n": 0}
    correct = 0
    n = 0
    prev = None
    for r in seq:
        if prev is not None:
            if prev == r["label"]:
                correct += 1
            n += 1
        prev = r["label"]
    return {"accuracy": round(_safe_div(correct, n), 4), "n": n}


def baseline_random(records, seed=12345):
    rng = np.random.default_rng(seed)
    seq = [r for r in records if not r["skip"] and r["label"] != AMBIG_LABEL]
    if not seq:
        return {"accuracy": 0.0, "n": 0}
    correct = sum(1 for r in seq if rng.choice(REGIMES) == r["label"])
    return {"accuracy": round(_safe_div(correct, len(seq)), 4), "n": len(seq)}


def baseline_accuracy(records, fn):
    seq = [r for r in records if not r["skip"] and r["label"] != AMBIG_LABEL]
    if not seq:
        return {"accuracy": 0.0, "n": 0}
    correct = 0
    for r in seq:
        try:
            p = fn(df=None, T=r["T"]) if fn is baseline_persistence else None
        except Exception:
            p = None
    # baseline_ema/adx need df; recompute via stored context not available here.
    return {"accuracy": 0.0, "n": len(seq), "note": "requires df; computed in evaluate_file"}


# ============================================================
# 9. MAIN
# ============================================================

def discover_files():
    files = []
    for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "data", "*.csv"))):
        base = os.path.basename(f)
        if "_" in base and base.replace(".csv", "").split("_")[0] in (
            "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "EURUSD", "SPX",
            "ADAUSDT", "XRPUSDT", "DOGEUSDT"
        ):
            files.append(f)
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", help="single CSV")
    ap.add_argument("--dir", help="directory of CSVs")
    ap.add_argument("--pattern", default="*_*.csv")
    ap.add_argument("--discover", action="store_true", help="auto-run all data/*.csv")
    ap.add_argument("--step", type=int, default=4)
    args = ap.parse_args()

    if args.step:
        global EVAL_STEP
        EVAL_STEP = args.step

    files = []
    if args.file:
        files = [args.file]
    elif args.dir:
        files = sorted(glob.glob(os.path.join(args.dir, args.pattern)))
    elif args.discover:
        files = discover_files()
    else:
        # default: discover
        files = discover_files()

    if not files:
        print("No input files. Use --file, --dir, or --discover.")
        return

    print(f"Evaluating {len(files)} file(s)\n")

    results = []
    for f in files:
        tf = os.path.basename(f).split("_")[1].replace(".csv", "")
        horizon = LABEL_HORIZON.get(tf, 24)
        print(f"> {os.path.basename(f)}  (label horizon={horizon})")
        res = evaluate_file(f, horizon)
        dq = res["data_quality"]
        print(f"    rows={res['n_rows']} quality_pass={dq['quality_pass']} "
              f"dup_ts={dq['duplicate_timestamps']} nan={dq['total_nan']}")
        results.append(res)

    # aggregate metrics
    per_file_metrics = {}
    all_records = []
    for res in results:
        key = f"{res['symbol']}_{res['timeframe']}"
        m = compute_metrics(res["records"])
        ch = churn_report(res["records"])
        tr = transition_performance(res["records"])
        per_file_metrics[key] = {
            "symbol": res["symbol"],
            "timeframe": res["timeframe"],
            "horizon": res["horizon"],
            "metrics": m,
            "churn": ch,
            "transitions": tr,
            "data_quality": res["data_quality"],
        }
        all_records.extend(res["records"])

    overall = compute_metrics(all_records)

    # accuracy by symbol / timeframe
    by_symbol = {}
    by_tf = {}
    for key, v in per_file_metrics.items():
        m = v["metrics"]
        by_symbol.setdefault(v["symbol"], []).append(m)
        by_tf.setdefault(v["timeframe"], []).append(m)

    def _avg(list_m, field):
        xs = [x[field] for x in list_m if isinstance(x.get(field), (int, float))]
        return round(float(np.mean(xs)), 4) if xs else None

    by_symbol_acc = {s: _avg(ms, "accuracy") for s, ms in by_symbol.items()}
    by_tf_acc = {t: _avg(ms, "accuracy") for t, ms in by_tf.items()}

    # simple baselines that need df are evaluated per-file (cheaper, same logic)
    # We compute EMA/ADX baselines by re-evaluating with the baselines.
    baseline_results = {}
    for res in results:
        df_full = load_csv(res["path"])
        recs = res["records"]
        seq = [r for r in recs if not r["skip"] and r["label"] != AMBIG_LABEL]
        if not seq:
            continue
        # recompute baselines predictions at each T
        preds = {"ema": [], "adx": [], "ema_adx": []}
        for r in seq:
            T = r["T"]
            try:
                preds["ema"].append(baseline_ema(df_full, T))
                preds["adx"].append(baseline_adx(df_full, T))
                preds["ema_adx"].append(baseline_ema_adx(df_full, T))
            except Exception:
                preds["ema"].append("RANGING")
                preds["adx"].append("RANGING")
                preds["ema_adx"].append("RANGING")
        y = [r["label"] for r in seq]
        base_acc = {}
        for name, plist in preds.items():
            correct = sum(1 for a, b in zip(plist, y) if a == b)
            base_acc[name] = round(_safe_div(correct, len(y)), 4)
        base_acc["persistence"] = baseline_persistence(recs)["accuracy"]
        base_acc["random"] = baseline_random(recs)["accuracy"]
        baseline_results[f"{res['symbol']}_{res['timeframe']}"] = base_acc

    # aggregate baseline across all files (macro)
    agg_base = {"ema": [], "adx": [], "ema_adx": [], "persistence": [], "random": []}
    for v in baseline_results.values():
        for k in agg_base:
            agg_base[k].append(v[k])
    agg_base_avg = {k: round(float(np.mean(xs)), 4) for k, xs in agg_base.items()}

    report = {
        "engine_version": QuantEngine.VERSION,
        "generated_utc": dt.datetime.utcnow().isoformat(),
        "config": {
            "min_history": MIN_HISTORY,
            "eval_step": EVAL_STEP,
            "label_horizon": LABEL_HORIZON,
            "ambiguous_label": AMBIG_LABEL,
        },
        "overall": overall,
        "by_symbol_accuracy": by_symbol_acc,
        "by_timeframe_accuracy": by_tf_acc,
        "per_file": per_file_metrics,
        "baselines": {
            "per_file": baseline_results,
            "aggregate_avg": agg_base_avg,
        },
    }

    out_json = "realdata_validation_report.json"
    with open(out_json, "w") as fp:
        json.dump(report, fp, indent=2, default=str)
    print(f"\nWrote {out_json}")

    # stdout summary
    print("\n" + "=" * 70)
    print("REAL-MARKET WALK-FORWARD VALIDATION SUMMARY")
    print("=" * 70)
    print(f"Overall accuracy (excl. UNKNOWN): {overall['accuracy']*100:.1f}%")
    print(f"Balanced accuracy:                {overall['balanced_accuracy']*100:.1f}%")
    print(f"ECE: {overall['ece']}   Brier: {overall['brier']}")
    print(f"High-confidence (>=0.80) errors: {overall['high_conf_errors']}")
    print(f"Valid samples: {overall['n_valid']}  UNKNOWN: {overall['n_unknown']}  "
          f"Skipped: {overall['n_skipped']}")
    print("\nPer-symbol accuracy:")
    for s, a in by_symbol_acc.items():
        print(f"  {s:10} {a*100:.1f}%")
    print("\nPer-timeframe accuracy:")
    for t, a in by_tf_acc.items():
        print(f"  {t:4} {a*100:.1f}%")
    print("\nBaseline comparison (aggregate avg accuracy):")
    for k, v in agg_base_avg.items():
        print(f"  {k:12} {v*100:.1f}%")
    print(f"  QUANTENGINE  {overall['accuracy']*100:.1f}%")


if __name__ == "__main__":
    main()
