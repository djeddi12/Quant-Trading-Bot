"""
PIPELINE V3.1 VALIDATION
========================

Compares, on REAL market data (the same 24,000 Binance candles), using an
engine-free out-of-sample labeler:

  A. Persistence baseline   (pred @ T = label @ T-1)
  B. V3.0 raw               (frozen engine, raw output)
  C. V3.1 hysteresis        (stabilized, raw confidence)
  D. V3.1 hysteresis + calibrated confidence

Protocol (anti-overfitting):
  * Chronological split per file: TRAIN 60% / VAL 20% / TEST 20%.
  * A parameter grid (confirmation, margin, min_duration) is scored on
    TRAIN+VAL only (no TEST access during selection).
  * Calibration (Platt/isotonic) is FIT on TRAIN+VAL only, applied to TEST.
  * Exactly ONE final V3.1 configuration is selected and frozen.

Reuses pipeline_realdata_test's independent labeler + metric functions
(imported, never duplicated) so ground truth stays engine-free.

Outputs:
  * v31_validation_report.json
  * (markdown produced by make_v31_report.py)
"""

import argparse
import glob
import json
import math
import os
import datetime as dt

import numpy as np
import pandas as pd

from quant_engine import QuantEngine
from quant_engine_v31 import (
    QuantEngineV31, ConfidenceCalibrator, stabilize_from_raw,
)

import pipeline_realdata_test as R

REGIMES = R.REGIMES
AMBIG = R.AMBIG_LABEL
MIN_HISTORY = R.MIN_HISTORY


# ============================================================
# EVALUATION PER SPLIT
# ============================================================

def _raw_v30_series(df, T_start, T_end):
    """Return list of raw V3.0 feature dicts for T in [T_start, T_end]."""
    out = []
    for T in range(T_start, T_end + 1):
        w = df.iloc[: T + 1].reset_index(drop=True)
        try:
            f = QuantEngine(w).generate_features()
        except Exception:
            out.append(None)
            continue
        f["T"] = T
        out.append(f)
    return out


def _label_series(df, T_start, T_end, horizon, thresholds):
    """Independent OOS labels for T in [T_start, T_end]."""
    labels = {}
    details = {}
    for T in range(T_start, T_end + 1):
        lab, det = R.independent_label(df, T, horizon, thresholds)
        labels[T] = lab
        details[T] = det
    return labels, details


def _to_records(preds, labels, confs):
    """Zip into per-candle records (skip None / UNKNOWN)."""
    recs = []
    for p, l, c in zip(preds, labels, confs):
        if p is None or l is None:
            continue
        if l == AMBIG:
            continue
        recs.append({"pred": p, "label": l, "conf": c})
    return recs


def _metrics_from_records(recs):
    y_true = [r["label"] for r in recs]
    y_pred = [r["pred"] for r in recs]
    conf = [r["conf"] for r in recs]
    if not recs:
        return {}
    # confusion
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
        per[reg] = {"precision": round(prec, 4), "recall": round(rec, 4),
                    "f1": round(f1, 4), "support": sum(1 for e in y_true if e == reg)}
    acc = sum(1 for e, a in zip(y_true, y_pred) if e == a) / len(y_true)
    recalls = [per[r]["recall"] for r in REGIMES if per[r]["support"] > 0]
    bal = sum(recalls) / len(recalls) if recalls else 0.0
    macro_f1 = np.mean([per[r]["f1"] for r in REGIMES])

    # calibration
    edges = [(0.0, 0.49), (0.50, 0.59), (0.60, 0.69), (0.70, 0.79),
             (0.80, 0.89), (0.90, 1.01)]
    buckets = []
    n_total = len(recs)
    ece = 0.0
    for lo, hi in edges:
        sub = [r for r in recs if lo <= r["conf"] < hi]
        if sub:
            ca = sum(1 for r in sub if r["pred"] == r["label"]) / len(sub)
            mid = (lo + (1.0 if hi == 1.01 else hi)) / 2.0
            ece += (len(sub) / n_total) * abs(mid - ca)
            buckets.append({"bucket": f"{lo:.2f}-{hi:.2f}", "n": len(sub),
                            "accuracy": round(ca, 4),
                            "avg_conf": round(float(np.mean([r["conf"] for r in sub])), 4)})
        else:
            buckets.append({"bucket": f"{lo:.2f}-{hi:.2f}", "n": 0,
                            "accuracy": None, "avg_conf": None})
    brier = float(np.mean([(r["conf"] - (1.0 if r["pred"] == r["label"] else 0.0)) ** 2
                          for r in recs]))
    hc = [r for r in recs if r["conf"] >= 0.80 and r["pred"] != r["label"]]

    # churn on predictions
    seq = [r["pred"] for r in recs]
    changes = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1]) if seq else 0
    durs = []
    cur = 1
    for i in range(1, len(seq)):
        if seq[i] == seq[i - 1]:
            cur += 1
        else:
            durs.append(cur)
            cur = 1
    durs.append(cur)

    return {
        "accuracy": round(acc, 4),
        "balanced_accuracy": round(bal, 4),
        "macro_f1": round(float(macro_f1), 4),
        "per_regime": per,
        "confusion": cm,
        "calibration": buckets,
        "ece": round(ece, 4),
        "brier": round(brier, 4),
        "high_conf_errors": len(hc),
        "high_conf_error_rate": round(len(hc) / n_total, 4),
        "n_valid": n_total,
        "churn_rate": round(changes / len(seq), 4) if seq else 0.0,
        "avg_duration": round(float(np.mean(durs)), 2) if durs else 0.0,
        "median_duration": round(float(np.median(durs)), 2) if durs else 0.0,
    }


def _transition_metrics(pred_seq, label_seq, label_T_map):
    """Transition precision/recall/F1 + detection delay + false/miss rates.

    A 'transition' in labels is a change from regime X to Y. We measure how
    well the PREDICTED sequence detects those label changes.
    """
    # label transitions
    lab_trans = []  # (index_in_seq, from, to)
    for i in range(1, len(label_seq)):
        if label_seq[i] != label_seq[i - 1] and label_seq[i] != AMBIG and label_seq[i - 1] != AMBIG:
            lab_trans.append((i, label_seq[i - 1], label_seq[i]))

    # predicted transitions
    pred_trans = []
    for i in range(1, len(pred_seq)):
        if pred_seq[i] != pred_seq[i - 1]:
            pred_trans.append(i)

    # detection: each label transition detected if a pred transition occurs
    # within +/- `tol` steps after it (and ideally lands on the new regime).
    tol = 10
    detected = 0
    delays = []
    for (idx, frm, to) in lab_trans:
        hit = None
        for pt in pred_trans:
            if idx <= pt <= idx + tol:
                hit = pt
                break
        if hit is not None:
            detected += 1
            delays.append(hit - idx)
    miss_rate = 1.0 - (detected / len(lab_trans)) if lab_trans else 0.0

    # precision: of predicted transitions, how many were near a true one
    matched_pred = 0
    for pt in pred_trans:
        near = any(abs(pt - lt[0]) <= tol for lt in lab_trans)
        if near:
            matched_pred += 1
    false_count = len(pred_trans) - matched_pred
    false_rate = false_count / len(pred_trans) if pred_trans else 0.0

    precision = matched_pred / len(pred_trans) if pred_trans else 0.0
    recall = detected / len(lab_trans) if lab_trans else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    return {
        "n_label_transitions": len(lab_trans),
        "n_pred_transitions": len(pred_trans),
        "transition_precision": round(precision, 4),
        "transition_recall": round(recall, 4),
        "transition_f1": round(f1, 4),
        "miss_rate": round(miss_rate, 4),
        "false_transition_rate": round(false_rate, 4),
        "avg_detection_delay": round(float(np.mean(delays)), 2) if delays else None,
        "median_detection_delay": round(float(np.median(delays)), 2) if delays else None,
    }


# ============================================================
# FULL PIPELINE FOR ONE FILE
# ============================================================

GRID = [
    {"confirmation": 2, "margin": 5, "min_duration": 2},
    {"confirmation": 3, "margin": 10, "min_duration": 3},
    {"confirmation": 4, "margin": 15, "min_duration": 5},
    {"confirmation": 5, "margin": 15, "min_duration": 8},
    {"confirmation": 8, "margin": 20, "min_duration": 12},
]


def process_file(path):
    df = R.load_csv(path)
    sym = os.path.basename(path).split("_")[0]
    tf = os.path.basename(path).split("_")[1].replace(".csv", "")
    horizon = R.LABEL_HORIZON.get(tf, 24)
    n = len(df)

    # chronological split
    i1 = int(n * 0.60)
    i2 = int(n * 0.80)
    TRAIN_END = i1 - 1
    VAL_END = i2 - 1
    TEST_END = n - 1 - horizon  # need future window

    # thresholds from TRAIN only (engine-free OOS labeler)
    train_thr = R._collect_label_thresholds(df.iloc[: i1], horizon)

    # ---- label all (computed once using future, independent of engine) ----
    all_labels = {}
    for T in range(MIN_HISTORY, TEST_END + 1, R.EVAL_STEP):
        lab, _ = R.independent_label(df, T, horizon, train_thr)
        all_labels[T] = lab

    # ---- RAW V3.0 series ONCE over whole file (engine per candle, but only
    #      once -- reused for selection, calibration, and all variants) ----
    raw_full = _raw_v30_series(df, MIN_HISTORY, TEST_END)
    # index by T -> feature
    raw_by_T = {T: r for T, r in zip(range(MIN_HISTORY, TEST_END + 1), raw_full)}

    def raw_regime_at(T):
        r = raw_by_T.get(T)
        return r["regime"] if r else None

    def raw_conf_at(T):
        r = raw_by_T.get(T)
        return float(r["regime_confidence"]) if r else 0.0

    def raw_scores_at(T):
        r = raw_by_T.get(T)
        return (r.get("regime_scores") or {}) if r else {}

    # ============================================================
    # PARAMETER SELECTION on TRAIN+VAL only (replay stabilizer in-memory)
    # ============================================================
    tv_Ts = list(range(MIN_HISTORY, VAL_END + 1, R.EVAL_STEP))
    tv_raw_regimes = [raw_regime_at(T) for T in tv_Ts]
    tv_raw_scores = [raw_scores_at(T) for T in tv_Ts]

    best_cfg = None
    best_score = -1
    selection_details = []
    for cfg in GRID:
        stab_preds = stabilize_from_raw(tv_raw_regimes, tv_raw_scores, cfg)
        labs = [all_labels.get(T) for T in tv_Ts]
        confs = [raw_conf_at(T) for T in tv_Ts]
        recs = _to_records(stab_preds, labs, confs)
        m = _metrics_from_records(recs)
        score = m.get("accuracy", 0) - 0.5 * m.get("churn_rate", 1.0)
        selection_details.append({"cfg": cfg, "accuracy": m.get("accuracy"),
                                  "churn_rate": m.get("churn_rate"), "score": round(score, 4)})
        if score > best_score:
            best_score = score
            best_cfg = cfg

    # ============================================================
    # CALIBRATION FIT on TRAIN+VAL (raw V3.0 confidences + correctness)
    # ============================================================
    calibrators = {}
    for method in ["platt", "isotonic"]:
        raw_confs = []
        correct = []
        for T in tv_Ts:
            lab = all_labels.get(T)
            if lab is None or lab == AMBIG:
                continue
            rr = raw_by_T.get(T)
            if rr is None:
                continue
            raw_confs.append(float(rr["regime_confidence"]))
            correct.append(1 if rr["regime"] == lab else 0)
        cal = ConfidenceCalibrator(method=method)
        cal.fit(raw_confs, correct)
        calibrators[method] = cal

    # ============================================================
    # EVALUATE on TEST (final, unseen)
    # ============================================================
    TEST_TS = list(range(i2, TEST_END + 1, R.EVAL_STEP))
    test_raw_regimes = [raw_regime_at(T) for T in TEST_TS]
    test_raw_scores = [raw_scores_at(T) for T in TEST_TS]
    test_raw_confs = [raw_conf_at(T) for T in TEST_TS]

    def labels_for(Ts):
        return [all_labels.get(T) for T in Ts]

    # A. persistence (pred @ T = label @ T-1)
    def persistence_preds(Ts):
        out = []
        prev = None
        for T in Ts:
            lab = all_labels.get(T)
            out.append(prev if (prev is not None and lab is not None) else lab)
            prev = lab
        return out

    # B. V3.0 raw
    v30_preds = [raw_regime_at(T) for T in TEST_TS]

    # C/D. V3.1 stabilized (+calibrated), replayed in-memory
    v31_preds = stabilize_from_raw(test_raw_regimes, test_raw_scores, best_cfg)
    cal = calibrators.get("platt")
    v31_confs = []
    v31c_preds = []
    for T, p in zip(TEST_TS, v31_preds):
        base_conf = raw_conf_at(T)
        if cal is not None and cal.fitted:
            v31c_preds.append(p)
            v31_confs.append(cal.predict(base_conf))
        else:
            v31c_preds.append(p)
            v31_confs.append(base_conf)

    labs_test = labels_for(TEST_TS)
    pers_preds = persistence_preds(TEST_TS)

    variants = {
        "A_persistence": (pers_preds, [0.5] * len(pers_preds), None),
        "B_v30_raw": (v30_preds, test_raw_confs, None),
        "C_v31_hysteresis": (v31_preds, [raw_conf_at(T) for T in TEST_TS], best_cfg),
        "D_v31_hysteresis_calib": (v31c_preds, v31_confs, best_cfg),
    }

    results = {}
    for name, (preds, confs, cfg) in variants.items():
        recs = _to_records(preds, labs_test, confs)
        m = _metrics_from_records(recs)
        pred_seq = [r["pred"] for r in recs]
        lab_seq = [r["label"] for r in recs]
        tm = _transition_metrics(pred_seq, lab_seq, {})
        m["transitions"] = tm
        results[name] = {"metrics": m, "config": cfg}

    return {
        "symbol": sym, "timeframe": tf, "horizon": horizon,
        "n_rows": n, "train_end": TRAIN_END, "val_end": VAL_END,
        "test_end": TEST_END,
        "selected_config": best_cfg,
        "selection_details": selection_details,
        "variants": results,
    }


# ============================================================
# MAIN
# ============================================================

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--file")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    if args.file:
        files = [args.file]
    else:
        files = sorted(glob.glob(os.path.join(here, "data", "*.csv")))

    per_file = {}
    for f in files:
        print(f"> processing {os.path.basename(f)}")
        per_file[os.path.basename(f)] = process_file(f)

    # aggregate across files per variant
    agg = {}
    for name in ["A_persistence", "B_v30_raw", "C_v31_hysteresis", "D_v31_hysteresis_calib"]:
        accs, churns, eces, hcs, bal = [], [], [], [], []
        for v in per_file.values():
            m = v["variants"][name]["metrics"]
            accs.append(m["accuracy"]); churns.append(m["churn_rate"])
            eces.append(m["ece"]); hcs.append(m["high_conf_error_rate"])
            bal.append(m["balanced_accuracy"])
        agg[name] = {
            "accuracy": round(float(np.mean(accs)), 4),
            "balanced_accuracy": round(float(np.mean(bal)), 4),
            "churn_rate": round(float(np.mean(churns)), 4),
            "ece": round(float(np.mean(eces)), 4),
            "high_conf_error_rate": round(float(np.mean(hcs)), 4),
        }

    report = {
        "engine_version": "3.1",
        "generated_utc": dt.datetime.utcnow().isoformat(),
        "method": "non-destructive hysteresis + empirical calibration on V3.0",
        "split": "chronological 60/20/20 train/val/test",
        "grid": GRID,
        "aggregate": agg,
        "per_file": per_file,
    }
    with open("v31_validation_report.json", "w") as fp:
        json.dump(report, fp, indent=2, default=str)
    print("Wrote v31_validation_report.json")

    print("\n=== AGGREGATE (mean over files) ===")
    for name in ["A_persistence", "B_v30_raw", "C_v31_hysteresis", "D_v31_hysteresis_calib"]:
        a = agg[name]
        print(f"  {name:24} acc={a['accuracy']:.3f} bal={a['balanced_accuracy']:.3f} "
              f"churn={a['churn_rate']:.3f} ece={a['ece']:.3f} hc={a['high_conf_error_rate']:.3f}")


if __name__ == "__main__":
    main()
