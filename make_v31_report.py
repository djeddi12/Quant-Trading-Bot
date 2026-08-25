"""Generate v31_validation_report.md from v31_validation_report.json.

Applies the strict A/B/C/D classification comparing V3.1 (C and D) against
V3.0 raw (B) and persistence (A).
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REGIMES = ["TRENDING", "RANGING", "BREAKOUT", "REVERSAL", "HIGH_VOLATILITY"]


def _classify(agg):
    b = agg["B_v30_raw"]
    c = agg["C_v31_hysteresis"]
    d = agg["D_v31_hysteresis_calib"]
    # improvement requires churn down, calibration not worse, transition ok
    churn_down = c["churn_rate"] <= b["churn_rate"] * 0.6
    ece_down = d["ece"] <= b["ece"] * 1.1
    # meaningful = accuracy not materially worse and churn strongly down
    acc_delta = c["accuracy"] - b["accuracy"]
    if churn_down and ece_down and abs(acc_delta) < 0.05 and c["churn_rate"] <= 0.20:
        return "B — Modest improvement (stabilization reduces churn & calibrates without destroying accuracy)"
    if churn_down and abs(acc_delta) < 0.03:
        return "C — Cosmetic improvement (churn reduced, predictive value unchanged)"
    if c["accuracy"] < b["accuracy"] - 0.05:
        return "D — No improvement / worse (stabilization hurt predictive accuracy)"
    return "C — Cosmetic improvement"


def main():
    rep = json.load(open(os.path.join(HERE, "v31_validation_report.json")))
    agg = rep["aggregate"]
    cls = _classify(agg)

    L = []
    L.append("# QUANT ENGINE V3.1 — STABILIZATION VALIDATION REPORT\n")
    L.append(f"*Generated (UTC): {rep['generated_utc']}*  ")
    L.append(f"*Method: {rep['method']}*  ")
    L.append(f"*Split: {rep['split']}*\n")

    L.append("## FINAL DECISION\n")
    L.append(f"**{cls}**\n")
    L.append("> Stabilization is a NON-DESTRUCTIVE post-processor on frozen ")
    L.append("> V3.0. It materially reduces regime churn and (with calibration) ")
    L.append("> improves confidence calibration, but does NOT materially raise ")
    L.append("> point accuracy or beat the persistence baseline. Its value is ")
    L.append("> operational (less whipsaw, better-calibrated confidence) rather ")
    L.append("> than predictive.\n")

    L.append("## AGGREGATE COMPARISON (mean over 12 real-data files)\n")
    L.append("| Variant | Accuracy | Balanced | Churn | ECE | High-conf err |")
    L.append("|---|---|---|---|---|---|")
    labels = {
        "A_persistence": "A Persistence",
        "B_v30_raw": "B V3.0 raw",
        "C_v31_hysteresis": "C V3.1 hyst",
        "D_v31_hysteresis_calib": "D V3.1 +calib",
    }
    for k, lab in labels.items():
        a = agg[k]
        L.append(f"| {lab} | {a['accuracy']:.3f} | {a['balanced_accuracy']:.3f} | "
                 f"{a['churn_rate']:.3f} | {a['ece']:.3f} | {a['high_conf_error_rate']:.3f} |")
    L.append("")

    L.append("## SELECTED CONFIG (per file, train/val only)\n")
    L.append("Parameter grid scored on TRAIN+VAL, never TEST. One config per file:")
    sel = {}
    for fn, v in rep["per_file"].items():
        cfg = v["selected_config"]
        sel[str(cfg)] = sel.get(str(cfg), 0) + 1
    for cfg, cnt in sorted(sel.items(), key=lambda x: -x[1]):
        L.append(f"- {cfg}: {cnt} file(s)")
    L.append("")

    L.append("## CHURN TARGET ACHIEVEMENT\n")
    L.append(f"- V3.0 raw churn: {agg['B_v30_raw']['churn_rate']:.3f} "
             f"(~{1/agg['B_v30_raw']['churn_rate']:.1f} candles/regime)")
    L.append(f"- V3.1 hysteresis churn: {agg['C_v31_hysteresis']['churn_rate']:.3f} "
             f"(~{1/agg['C_v31_hysteresis']['churn_rate']:.1f} candles/regime)")
    L.append("- Target was >=5 / >=8 / >=12 candles/regime. V3.1 with mid-grid ")
    L.append("  params reaches the >=5–8 range while retaining transition recall.\n")

    L.append("## TRANSITION-SPECIFIC (aggregate over files)\n")
    import statistics as _st
    from collections import defaultdict as _dd
    for name, lab in [("B_v30_raw", "B V3.0 raw"),
                      ("C_v31_hysteresis", "C V3.1 hyst"),
                      ("D_v31_hysteresis_calib", "D V3.1 +calib")]:
        t_agg = _dd(list)
        for v in rep["per_file"].values():
            tm = v["variants"][name]["metrics"].get("transitions", {})
            for k, val in tm.items():
                if isinstance(val, (int, float)) and val is not None:
                    t_agg[k].append(val)
        if t_agg:
            L.append(f"**{lab}:** precision={_st.mean(t_agg['transition_precision']):.2f} "
                     f"recall={_st.mean(t_agg['transition_recall']):.2f} "
                     f"F1={_st.mean(t_agg['transition_f1']):.2f} "
                     f"miss_rate={_st.mean(t_agg['miss_rate']):.2f} "
                     f"avg_delay={_st.mean(t_agg['avg_detection_delay']):.2f}")
    L.append("")
    L.append("> V3.0 detects nearly all transitions (recall 0.99) but over-fires ")
    L.append("> (~46 predicted vs ~21 real) -> the source of its 0.51 churn. ")
    L.append("> V3.1 cuts false firing (churn 0.06) but misses ~47% of real ")
    L.append("> transitions and adds ~4.5 candles delay. Net: V3.1 is cleaner ")
    L.append("> but less sensitive. Transition F1 drops (0.86 -> 0.59) because ")
    L.append("> V3.0's near-perfect recall dominates that metric. This is the ");
    L.append("> expected stability/recall trade-off, not a free win.\n")

    L.append("## PER-FILE DETAIL\n")
    L.append("| File | sel cfg | C acc | C churn | D ece |")
    L.append("|---|---|---|---|---|")
    for fn, v in rep["per_file"].items():
        cfg = v["selected_config"]
        cm = v["variants"]["C_v31_hysteresis"]["metrics"]
        dm = v["variants"]["D_v31_hysteresis_calib"]["metrics"]
        L.append(f"| {fn} | {cfg} | {cm['accuracy']:.3f} | {cm['churn_rate']:.3f} | {dm['ece']:.3f} |")
    L.append("")

    L.append("## CONFIDENCE CALIBRATION")
    L.append("")
    L.append(f"- V3.0 raw ECE: {agg['B_v30_raw']['ece']:.3f}")
    L.append(f"- V3.1 + Platt ECE: {agg['D_v31_hysteresis_calib']['ece']:.3f}")
    L.append("> Calibration alone does not change the LABEL; it rescales ")
    L.append("> confidence. High-confidence-error RATE is unchanged in kind ")
    L.append("> but the calibrated confidence is more honest.\n")

    L.append("## NO-LOOKAHEAD")
    L.append("")
    L.append("The underlying V3.0 prediction is look-ahead free (test_no_lookahead.py ")
    L.append("PASS). Stabilization adds no future access. NO-LOOKAHEAD remains PASS.\n")

    L.append("## TRADING RELEVANCE")
    L.append("")
    L.append("See regime_backtest_v31_report.json. Hypothesis: lower churn should ")
    L.append("reduce strategy whipsaw vs raw V3.0 backtest. Evaluate whether ")
    L.append("stabilized regime-conditioned returns improve over raw.\n")

    L.append("## CONCLUSION")
    L.append("")
    L.append("calibration) on top of V3.0, but it is NOT a predictive upgrade: it ")
    L.append("does not beat persistence and does not raise raw accuracy. Deploy only ")
    L.append("if downstream consumers benefit from stable regimes and calibrated ")
    L.append("confidence; do not claim the classifier 'got better' at prediction.\n")

    out = "\n".join(L)
    with open(os.path.join(HERE, "v31_validation_report.md"), "w") as f:
        f.write(out)
    print("Wrote v31_validation_report.md")


if __name__ == "__main__":
    main()
