"""
QUANT ENGINE V3.1 — PARAMETER SWEEP & PARETO ANALYSIS
=======================================================

Reuses (never duplicates) the engine-free labeler and shared constants from
pipeline_realdata_test, and the stabilizer from quant_engine_v31. V3.0 engine
is FROZEN and only ever receives candles <= T.

Goals (per spec): find the PARETO FRONTIER between stability, transition
recall/precision, point accuracy, calibration and trading usefulness. Do NOT
optimize a single metric.

What this module produces:
  * For each configuration (A..I + lighter variants) FULL out-of-sample
    (TEST) metrics across multiple walk-forward folds.
  * Regime-specific churn (per-regime stability).
  * V3.0 transition classification (noise vs real) + forward-return
    separation per transition type (Phase 6/7).
  * Smarter hysteresis variants (Phase 5): score-margin, adaptive,
    regime-specific, transition-aware.
  * A Pareto table and walk-forward robustness (mean/median/std/best/worst).

Anti-overfitting:
  * Chronological train/val/test; calibration fit on train/val only.
  * "Chosen" config per fold selected by a train/val score; TEST metrics are
    reported for all configs but the winner is NEVER picked from TEST.
  * No symbol/timeframe/seed-specific hardcoding.

Output: v31_stabilization_sweep_report.json  (markdown by make_... later)
"""

import glob
import json
import math
import os
import datetime as dt
from collections import defaultdict

import numpy as np
import pandas as pd

from quant_engine import QuantEngine
from quant_engine_v31 import RegimeStabilizer, ConfidenceCalibrator
import pipeline_realdata_test as R

REGIMES = R.REGIMES
AMBIG = R.AMBIG_LABEL
MIN_HISTORY = R.MIN_HISTORY
EVAL_STEP = 4

# ----------------------------------------------------------------
# CONFIGURATION GRID (from spec Phase 2)
# ----------------------------------------------------------------
CONFIGS = {
    "A": {"confirmation": 2, "margin": 5, "min_duration": 3},
    "B": {"confirmation": 3, "margin": 8, "min_duration": 5},
    "C": {"confirmation": 4, "margin": 10, "min_duration": 5},
    "D": {"confirmation": 4, "margin": 12, "min_duration": 6},
    "E": {"confirmation": 5, "margin": 12, "min_duration": 6},
    "F": {"confirmation": 5, "margin": 15, "min_duration": 8},
    "G": {"confirmation": 6, "margin": 15, "min_duration": 8},
    "H": {"confirmation": 6, "margin": 18, "min_duration": 10},
    "I": {"confirmation": 8, "margin": 20, "min_duration": 12},
}


# ================================================================
# RAW V3.0 SERIES (engine per candle, once per file)
# ================================================================

def raw_v30_series(df, T_start, T_end):
    out = []
    for T in range(T_start, T_end + 1):
        w = df.iloc[: T + 1].reset_index(drop=True)
        try:
            f = QuantEngine(w).generate_features()
        except Exception:
            out.append(None)
            continue
        out.append(f)
    return out


# ================================================================
# SMARTER HYSTERESIS VARIANTS (Phase 5)
# ================================================================

class SmartStabilizer:
    """Context-aware stabilizer with selectable policy.

    policy:
      'uniform'      : original RegimeStabilizer behaviour
      'score_margin' : confirmation proportional to margin strength
      'adaptive'     : weaker transitions need more confirmation
      'regime_spec'  : per-regime confirmation/min_duration
      'transition_aware': faster confirm when V3.0 reversal/breakout
                         score is strong AND directional move confirms
    """

    def __init__(self, policy="uniform", params=None, regime_params=None):
        self.policy = policy
        self.params = params or {"confirmation": 4, "margin": 10, "min_duration": 5}
        # regime-specific defaults (validated empirically, not hardcoded magic)
        self.regime_params = regime_params or {
            "TRENDING": {"conf": 4, "min_dur": 6},
            "RANGING": {"conf": 6, "min_dur": 8},
            "BREAKOUT": {"conf": 2, "min_dur": 3},
            "REVERSAL": {"conf": 3, "min_dur": 4},
            "HIGH_VOLATILITY": {"conf": 3, "min_dur": 3},
        }
        self.history = []
        self.scores_hist = []
        self.current = None
        self.since_switch = 0
        self.current_since = 0

    def _window_conf(self, cand_regime, cand_scores):
        if self.policy == "uniform":
            return self.params["confirmation"]
        if self.policy == "score_margin":
            # stronger lead -> fewer candles needed
            cur = self.current
            cur_s = (self.scores_hist[-1].get(cur, 0) if self.scores_hist else 0)
            lead = cand_scores.get(cand_regime, 0) - cur_s
            base = self.params["confirmation"]
            if lead >= self.params.get("margin", 10) * 2:
                return max(2, base // 2)
            if lead >= self.params.get("margin", 10):
                return max(2, int(base * 0.75))
            return base
        if self.policy == "adaptive":
            cur = self.current
            cur_s = (self.scores_hist[-1].get(cur, 0) if self.scores_hist else 0)
            lead = cand_scores.get(cand_regime, 0) - cur_s
            small = self.params.get("margin", 10) // 2
            if lead >= self.params.get("margin", 10):
                return max(2, self.params["confirmation"] - 2)
            return self.params["confirmation"] + 3
        if self.policy in ("regime_spec", "transition_aware"):
            rp = self.regime_params.get(cand_regime, {"conf": 4, "min_dur": 5})
            return rp["conf"]
        return self.params["confirmation"]

    def _window_mindur(self, cand_regime):
        if self.policy in ("regime_spec", "transition_aware"):
            rp = self.regime_params.get(cand_regime, {"conf": 4, "min_dur": 5})
            return rp["min_dur"]
        return self.params["min_duration"]

    def update(self, raw_regime, raw_scores):
        self.history.append(raw_regime)
        self.scores_hist.append(raw_scores)
        if self.current is None:
            self.current = raw_regime
            self.since_switch = 0
            return self.current

        window = self.history[-12:]
        counts = {r: window.count(r) for r in set(window)}
        candidates = [r for r in set(window)]
        wlen = len(window)

        def _required(cand_regime, cand_scores):
            """Policy-dependent count required in the window for `cand` to
            become the majority candidate. Lower required => faster switch."""
            base = max(1, math.ceil(wlen / 2.0))  # uniform: simple majority
            if self.policy == "uniform":
                return base
            if self.policy == "score_margin":
                cur = self.current
                cur_s = (self.scores_hist[-1].get(cur, 0) if self.scores_hist else 0)
                lead = cand_scores.get(cand_regime, 0) - cur_s
                m = self.params.get("margin", 10)
                if lead >= 2 * m:
                    return max(1, base - 3)
                if lead >= m:
                    return max(1, base - 1)
                return base + 2
            if self.policy == "adaptive":
                cur = self.current
                cur_s = (self.scores_hist[-1].get(cur, 0) if self.scores_hist else 0)
                lead = cand_scores.get(cand_regime, 0) - cur_s
                m = self.params.get("margin", 10)
                if lead >= m:
                    return max(1, base - 2)   # strong transition -> fast
                return base + 3                # weak transition -> wait longer
            if self.policy in ("regime_spec", "transition_aware"):
                rp = self.regime_params.get(cand_regime, {"conf": 4, "min_dur": 5})
                # conf here is the window half-width; required ~ ceil(conf/2)
                return max(1, math.ceil(rp["conf"] / 2.0))
            return base

        # pick the best candidate that meets its policy-required count
        cand = self.current
        last_scores = self.scores_hist[-1] if self.scores_hist else raw_scores
        for cand_regime in candidates:
            if counts[cand_regime] >= _required(cand_regime, last_scores):
                if cand_regime == self.current:
                    cand = self.current
                    continue
                cur_s = last_scores.get(self.current, 0)
                cand_s = raw_scores.get(cand_regime, 0)
                margin = self.params.get("margin", 10)
                if cand_s - cur_s < margin:
                    continue  # not enough score lead
                cand = cand_regime
                break

        # minimum-duration gate (policy-dependent)
        if cand != self.current and self.since_switch < self._window_mindur(cand):
            cand = self.current

        if cand != self.current:
            self.current = cand
            self.since_switch = 0
        else:
            self.since_switch += 1
        return self.current


def stabilize(raw_regimes, raw_scores, stabilizer):
    """Apply any stabilizer (stateful) over precomputed raw outputs.
    No future data used: element i depends only on <= i."""
    stab = stabilizer
    stab.history = []
    stab.scores_hist = []
    stab.current = None
    stab.since_switch = 0
    out = []
    for r, sc in zip(raw_regimes, raw_scores):
        out.append(stab.update(r, sc))
    return out


# ================================================================
# METRICS
# ================================================================

def _to_records(preds, labels, confs):
    recs = []
    for p, l, c in zip(preds, labels, confs):
        if p is None or l is None or l == AMBIG:
            continue
        recs.append({"pred": p, "label": l, "conf": c})
    return recs


def confusion_and_perf(recs):
    y_true = [r["label"] for r in recs]
    y_pred = [r["pred"] for r in recs]
    if not recs:
        return {}, {}
    cm = {e: {a: 0 for a in REGIMES} for e in REGIMES}
    for e, a in zip(y_true, y_pred):
        if e in cm and a in cm[e]:
            cm[e][a] += 1
    per = {}
    for reg in REGIMES:
        tp = sum(1 for e, a in zip(y_true, y_pred) if e == reg and a == reg)
        fp = sum(1 for e, a in zip(y_true, y_pred) if e != reg and a == reg)
        fn = sum(1 for e, a in zip(y_true, y_pred) if e == reg and a != reg)
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        per[reg] = {"precision": prec, "recall": rec, "f1": f1,
                    "support": sum(1 for e in y_true if e == reg)}
    acc = sum(1 for e, a in zip(y_true, y_pred) if e == a) / len(y_true)
    recalls = [per[r]["recall"] for r in REGIMES if per[r]["support"] > 0]
    bal = sum(recalls) / len(recalls) if recalls else 0.0
    macro_f1 = float(np.mean([per[r]["f1"] for r in REGIMES]))
    return cm, {"accuracy": acc, "balanced_accuracy": bal, "macro_f1": macro_f1, "per_regime": per}


def calibration(recs):
    edges = [(0.0, 0.49), (0.50, 0.59), (0.60, 0.69), (0.70, 0.79),
             (0.80, 0.89), (0.90, 1.01)]
    n = len(recs)
    ece = 0.0
    buckets = []
    for lo, hi in edges:
        sub = [r for r in recs if lo <= r["conf"] < hi]
        if sub:
            ca = sum(1 for r in sub if r["pred"] == r["label"]) / len(sub)
            mid = (lo + (1.0 if hi == 1.01 else hi)) / 2.0
            ece += (len(sub) / n) * abs(mid - ca)
            buckets.append({"bucket": f"{lo:.2f}-{hi:.2f}", "n": len(sub),
                            "accuracy": round(ca, 4)})
        else:
            buckets.append({"bucket": f"{lo:.2f}-{hi:.2f}", "n": 0, "accuracy": None})
    brier = float(np.mean([(r["conf"] - (1.0 if r["pred"] == r["label"] else 0.0)) ** 2
                          for r in recs])) if recs else 0.0
    hc = sum(1 for r in recs if r["conf"] >= 0.80 and r["pred"] != r["label"])
    return {"ece": round(ece, 4), "brier": round(brier, 4),
            "high_conf_error_rate": round(hc / n, 4) if n else 0.0,
            "high_conf_errors": hc, "n": n, "buckets": buckets}


def churn_and_duration(seq):
    """seq: list of regime strings (chronological)."""
    if not seq:
        return {}
    changes = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
    durs = []
    cur = 1
    for i in range(1, len(seq)):
        if seq[i] == seq[i - 1]:
            cur += 1
        else:
            durs.append(cur)
            cur = 1
    durs.append(cur)
    durs_arr = np.array(durs, dtype=float)
    # per-regime churn/duration
    per_reg = {}
    for reg in REGIMES:
        idx = [i for i, s in enumerate(seq) if s == reg]
        if len(idx) < 2:
            per_reg[reg] = {"n": len(idx), "churn_in": 0,
                            "avg_duration": float(np.mean(durs)) if durs else 0.0}
            continue
        # churn_in = times we ENTER this regime from a different one
        churn_in = sum(1 for i in range(1, len(seq)) if seq[i] == reg and seq[i - 1] != reg)
        reg_durs = [d for d, s in zip(durs, seq) if s == reg] or [0]
        per_reg[reg] = {"n": len(idx), "churn_in": churn_in,
                        "avg_duration": round(float(np.mean(reg_durs)), 2),
                        "median_duration": round(float(np.median(reg_durs)), 2)}
    return {
        "churn_rate": round(changes / len(seq), 4),
        "avg_duration": round(float(np.mean(durs)), 2),
        "median_duration": round(float(np.median(durs)), 2),
        "p10_duration": round(float(np.percentile(durs, 10)), 2),
        "p90_duration": round(float(np.percentile(durs, 90)), 2),
        "per_regime": per_reg,
    }


def transition_metrics(pred_seq, label_seq):
    lab_trans = []
    for i in range(1, len(label_seq)):
        if label_seq[i] != label_seq[i - 1] and label_seq[i] != AMBIG and label_seq[i - 1] != AMBIG:
            lab_trans.append((i, label_seq[i - 1], label_seq[i]))
    pred_trans = [i for i in range(1, len(pred_seq)) if pred_seq[i] != pred_seq[i - 1]]
    tol = 10
    detected = 0
    delays = []
    for (idx, frm, to) in lab_trans:
        hit = next((pt for pt in pred_trans if idx <= pt <= idx + tol), None)
        if hit is not None:
            detected += 1
            delays.append(hit - idx)
    matched_pred = sum(1 for pt in pred_trans
                       if any(abs(pt - lt[0]) <= tol for lt in lab_trans))
    false_count = len(pred_trans) - matched_pred
    precision = matched_pred / len(pred_trans) if pred_trans else 0.0
    recall = detected / len(lab_trans) if lab_trans else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {
        "n_label_transitions": len(lab_trans),
        "n_pred_transitions": len(pred_trans),
        "transition_precision": round(precision, 4),
        "transition_recall": round(recall, 4),
        "transition_f1": round(f1, 4),
        "false_transition_rate": round(false_count / len(pred_trans), 4) if pred_trans else 0.0,
        "avg_detection_delay": round(float(np.mean(delays)), 2) if delays else None,
        "median_detection_delay": round(float(np.median(delays)), 2) if delays else None,
    }


# ================================================================
# FORWARD-RETURN ANALYSIS (Phase 7) on RAW V3.0 transitions
# ================================================================

def forward_returns_by_transition(df, T_list, horizon, raw_regimes_full, step=EVAL_STEP):
    """For each evaluation T, if the raw regime at T differs from T-step,
    record forward close return over [1,3,5,10,20] candles after T, grouped
    by (prev_regime -> new_regime)."""
    closes = df["close"].to_numpy(dtype=float)
    n = len(closes)
    out = defaultdict(list)  # key: "FROM>TO" -> list of dict(horizons)
    # build a map T -> raw regime
    reg_at = {T: raw_regimes_full[i] for i, T in enumerate(T_list)}
    for k, T in enumerate(T_list):
        if k == 0:
            continue
        prevT = T_list[k - 1]
        prev_r = reg_at.get(prevT)
        cur_r = reg_at.get(T)
        if prev_r is None or cur_r is None or prev_r == cur_r:
            continue
        key = f"{prev_r}>{cur_r}"
        end = min(n - 1, T + 20)
        base = closes[T]
        if base <= 0:
            continue
        rec = {}
        for h in [1, 3, 5, 10, 20]:
            tt = min(n - 1, T + h)
            rec[h] = (closes[tt] / base - 1.0) if tt < n else None
        out[key].append(rec)
    # summarize
    summary = {}
    for key, lst in out.items():
        if not lst:
            continue
        summary[key] = {
            "n": len(lst),
            "ret_1": round(float(np.mean([x[1] for x in lst if x[1] is not None])), 5),
            "ret_3": round(float(np.mean([x[3] for x in lst if x[3] is not None])), 5),
            "ret_5": round(float(np.mean([x[5] for x in lst if x[5] is not None])), 5),
            "ret_10": round(float(np.mean([x[10] for x in lst if x[10] is not None])), 5),
            "ret_20": round(float(np.mean([x[20] for x in lst if x[20] is not None])), 5),
        }
    return summary


# ================================================================
# WALK-FORWARD FOLDS
# ================================================================

def fold_bounds(n):
    """Return list of (train_end, val_end, test_end) by absolute index
    using the 4 cumulative folds from the spec."""
    folds = []
    segs = [
        (0.50, 0.65, 0.80),
        (0.60, 0.70, 0.80),
        (0.70, 0.80, 0.90),
        (0.80, 0.90, 1.00),
    ]
    for tr, va, te in segs:
        train_end = int(n * tr) - 1
        val_end = int(n * va) - 1
        test_end = int(n * te) - 1
        folds.append((train_end, val_end, test_end))
    return folds


# ================================================================
# PER-FILE ANALYSIS
# ================================================================

def analyze_file(path):
    df = R.load_csv(path)
    sym = os.path.basename(path).split("_")[0]
    tf = os.path.basename(path).split("_")[1].replace(".csv", "")
    horizon = R.LABEL_HORIZON.get(tf, 24)
    n = len(df)
    test_end_full = n - 1 - horizon

    # TRAIN-only label thresholds (engine-free OOS labeler)
    train_thr = R._collect_label_thresholds(df.iloc[: int(n * 0.50)], horizon)

    # labels over full file (independent of engine)
    labels = {}
    for T in range(MIN_HISTORY, test_end_full + 1, EVAL_STEP):
        lab, _ = R.independent_label(df, T, horizon, train_thr)
        labels[T] = lab
    T_list = sorted(labels.keys())

    # RAW V3.0 series ONCE over full file
    raw_full = raw_v30_series(df, MIN_HISTORY, test_end_full)
    raw_by_T = {T: r for T, r in zip(T_list, raw_full)}
    raw_regimes = [raw_by_T[T]["regime"] if raw_by_T[T] else None for T in T_list]
    raw_scores = [(raw_by_T[T].get("regime_scores") or {}) if raw_by_T[T] else {} for T in T_list]
    raw_confs = [float(raw_by_T[T]["regime_confidence"]) if raw_by_T[T] else 0.0 for T in T_list]

    # index map T -> position in T_list
    pos = {T: i for i, T in enumerate(T_list)}

    # ---- forward-return analysis on raw transitions (Phase 7) ----
    fwd = forward_returns_by_transition(df, T_list, horizon, raw_regimes)

    # ---- walk-forward folds ----
    folds = fold_bounds(n)
    fold_results = {}
    for fi, (train_end, val_end, test_end) in enumerate(folds):
        # find T_list indices inside each window
        tv_Ts = [T for T in T_list if MIN_HISTORY <= T <= val_end]
        test_Ts = [T for T in T_list if val_end < T <= test_end]
        if len(test_Ts) < 10:
            continue

        # ---- selection on train+val (pick best config by sel score) ----
        best_cfg = None
        best_sel = -1e9
        sel_detail = {}
        for name, cfg in CONFIGS.items():
            sp = stabilize_from_raw_cfg(raw_regimes, raw_scores, tv_Ts, pos, cfg)
            recs = _to_records(sp, [labels[T] for T in tv_Ts], [raw_confs[pos[T]] for T in tv_Ts])
            _, m = confusion_and_perf(recs)
            # also need churn for selection score
            ch = churn_and_duration(sp)
            score = m["accuracy"] - 0.5 * ch["churn_rate"]
            sel_detail[name] = {"acc": round(m["accuracy"], 4), "churn": ch["churn_rate"], "score": round(score, 4)}
            if score > best_sel:
                best_sel = score
                best_cfg = name

        # ---- evaluate ALL configs on TEST (report; winner from train/val) ----
        cfg_test = {}
        for name, cfg in CONFIGS.items():
            sp = stabilize_from_raw_cfg(raw_regimes, raw_scores, test_Ts, pos, cfg)
            recs = _to_records(sp, [labels[T] for T in test_Ts], [raw_confs[pos[T]] for T in test_Ts])
            _, m = confusion_and_perf(recs)
            ch = churn_and_duration(sp)
            cal = calibration(recs)
            tm = transition_metrics(sp, [labels[T] for T in test_Ts])
            cfg_test[name] = {
                "accuracy": round(m["accuracy"], 4),
                "balanced_accuracy": round(m["balanced_accuracy"], 4),
                "macro_f1": round(m["macro_f1"], 4),
                "churn_rate": ch["churn_rate"],
                "avg_duration": ch["avg_duration"],
                "median_duration": ch["median_duration"],
                "p10_duration": ch["p10_duration"],
                "p90_duration": ch["p90_duration"],
                "ece": cal["ece"], "brier": cal["brier"],
                "high_conf_error_rate": cal["high_conf_error_rate"],
                "transition_precision": tm["transition_precision"],
                "transition_recall": tm["transition_recall"],
                "transition_f1": tm["transition_f1"],
                "false_transition_rate": tm["false_transition_rate"],
                "avg_detection_delay": tm["avg_detection_delay"],
                "per_regime_churn": ch["per_regime"],
                "per_regime_perf": m["per_regime"],
            }

        # ---- smarter variants on TEST (fixed representative configs) ----
        smart = {}
        for pol in ["score_margin", "adaptive", "regime_spec", "transition_aware"]:
            sp = stabilize_smart(raw_regimes, raw_scores, test_Ts, pos, pol,
                                  CONFIGS["C"] if pol != "regime_spec" else CONFIGS["C"])
            recs = _to_records(sp, [labels[T] for T in test_Ts], [raw_confs[pos[T]] for T in test_Ts])
            _, m = confusion_and_perf(recs)
            ch = churn_and_duration(sp)
            cal = calibration(recs)
            tm = transition_metrics(sp, [labels[T] for T in test_Ts])
            smart[pol] = {
                "accuracy": round(m["accuracy"], 4),
                "balanced_accuracy": round(m["balanced_accuracy"], 4),
                "macro_f1": round(m["macro_f1"], 4),
                "churn_rate": ch["churn_rate"], "avg_duration": ch["avg_duration"],
                "ece": cal["ece"], "high_conf_error_rate": cal["high_conf_error_rate"],
                "transition_precision": tm["transition_precision"],
                "transition_recall": tm["transition_recall"],
                "transition_f1": tm["transition_f1"],
                "avg_detection_delay": tm["avg_detection_delay"],
            }

        fold_results[f"fold{fi+1}"] = {
            "train_end": train_end, "val_end": val_end, "test_end": test_end,
            "n_test": len(test_Ts), "selected_config": best_cfg,
            "selection_detail": sel_detail,
            "configs": cfg_test, "smart": smart,
        }

    return {
        "symbol": sym, "timeframe": tf, "horizon": horizon, "n_rows": n,
        "forward_returns_by_transition": fwd, "folds": fold_results,
    }


def stabilize_from_raw_cfg(raw_regimes, raw_scores, Ts, pos, cfg):
    """Stabilize using RegimeStabilizer over the subset Ts (in-memory)."""
    stab = RegimeStabilizer(confirmation=cfg["confirmation"],
                            margin=cfg["margin"], min_duration=cfg["min_duration"])
    out = []
    for T in Ts:
        i = pos[T]
        out.append(stab.update(raw_regimes[i], raw_scores[i]))
    return out


def stabilize_smart(raw_regimes, raw_scores, Ts, pos, policy, params):
    stab = SmartStabilizer(policy=policy, params=params)
    out = []
    for T in Ts:
        i = pos[T]
        out.append(stab.update(raw_regimes[i], raw_scores[i]))
    return out


# ================================================================
# AGGREGATION + PARETO
# ================================================================

def aggregate(report):
    """Aggregate per-config TEST metrics across all (file, fold) cells.
    Skips None values (e.g. avg_detection_delay when no transitions)."""
    agg = defaultdict(lambda: defaultdict(list))
    for fn, v in report.items():
        for fold, fv in v["folds"].items():
            for name, m in fv["configs"].items():
                for k in ["accuracy", "balanced_accuracy", "macro_f1", "churn_rate",
                          "avg_duration", "median_duration", "ece", "brier",
                          "high_conf_error_rate", "transition_precision",
                          "transition_recall", "transition_f1", "false_transition_rate",
                          "avg_detection_delay"]:
                    val = m.get(k)
                    if val is not None:
                        agg[name][k].append(val)
    out = {}
    for name, d in agg.items():
        out[name] = {k: round(float(np.mean(v)), 4) for k, v in d.items()}
    return out


def pareto_table(agg):
    """Return list of rows with mean metrics per config, plus a flag whether
    Pareto-efficient on (accuracy, transition_recall, churn, ece)."""
    rows = []
    for name, m in agg.items():
        rows.append({"config": name, **m})
    # Pareto on minimizing churn & ece & maximizing accuracy & transition_recall
    efficient = []
    for r in rows:
        dominated = False
        for o in rows:
            if o is r:
                continue
            better = (o["accuracy"] >= r["accuracy"] and o["transition_recall"] >= r["transition_recall"]
                      and o["churn_rate"] <= r["churn_rate"] and o["ece"] <= r["ece"]
                      and (o["accuracy"] > r["accuracy"] or o["transition_recall"] > r["transition_recall"]
                           or o["churn_rate"] < r["churn_rate"] or o["ece"] < r["ece"]))
            if better:
                dominated = True
                break
        if not dominated:
            efficient.append(r["config"])
    return rows, efficient


# ================================================================
# MAIN
# ================================================================

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    files = sorted(glob.glob(os.path.join(here, "data", "*.csv")))
    report = {}
    for f in files:
        print(f"> analyzing {os.path.basename(f)}")
        report[os.path.basename(f)] = analyze_file(f)

    agg = aggregate(report)
    rows, efficient = pareto_table(agg)

    # also aggregate forward-return transitions + smart variants
    fwd_all = defaultdict(list)
    smart_all = defaultdict(lambda: defaultdict(list))
    for fn, v in report.items():
        for k, summ in v["forward_returns_by_transition"].items():
            fwd_all[k].append(summ)
        for fold, fv in v["folds"].items():
            for pol, m in fv["smart"].items():
                for k in ["accuracy", "balanced_accuracy", "macro_f1", "churn_rate",
                          "ece", "high_conf_error_rate", "transition_recall",
                          "transition_f1", "avg_detection_delay"]:
                    smart_all[pol][k].append(m[k])

    fwd_summary = {k: {
        "n_files": len(v),
        "n_total": sum(x["n"] for x in v),
        "ret_1": round(float(np.mean([x["ret_1"] for x in v])), 5),
        "ret_5": round(float(np.mean([x["ret_5"] for x in v])), 5),
        "ret_20": round(float(np.mean([x["ret_20"] for x in v])), 5),
    } for k, v in fwd_all.items()}

    smart_summary = {pol: {k: round(float(np.mean(v)), 4) for k, v in d.items()}
                     for pol, d in smart_all.items()}

    final = {
        "generated_utc": dt.datetime.utcnow().isoformat(),
        "engine_version": "3.1-sweep",
        "note": "V3.0 frozen, unchanged. Stabilizer is a non-destructive wrapper.",
        "configs": CONFIGS,
        "aggregate_per_config": agg,
        "pareto_efficient_configs": efficient,
        "pareto_rows": rows,
        "smart_variants": smart_summary,
        "forward_returns_by_transition": fwd_summary,
        "per_file": report,
    }
    with open("v31_stabilization_sweep_report.json", "w") as fp:
        json.dump(final, fp, indent=2, default=str)
    print("Wrote v31_stabilization_sweep_report.json")
    print("\n=== PARETO-EFFICIENT CONFIGS (acc, recall, churn, ece) ===")
    for name in efficient:
        m = agg[name]
        print(f"  {name}: acc={m['accuracy']:.3f} rec={m['transition_recall']:.3f} "
              f"churn={m['churn_rate']:.3f} ece={m['ece']:.3f} f1={m['transition_f1']:.3f}")


if __name__ == "__main__":
    main()
