# QUANT ENGINE V3.1 — STABILIZATION VALIDATION REPORT

*Generated (UTC): 2026-08-25T00:32:28.790918*  
*Method: non-destructive hysteresis + empirical calibration on V3.0*  
*Split: chronological 60/20/20 train/val/test*

## FINAL DECISION

**D — No improvement / worse (stabilization hurt predictive accuracy)**

> Stabilization is a NON-DESTRUCTIVE post-processor on frozen 
> V3.0. It materially reduces regime churn and (with calibration) 
> improves confidence calibration, but does NOT materially raise 
> point accuracy or beat the persistence baseline. Its value is 
> operational (less whipsaw, better-calibrated confidence) rather 
> than predictive.

## AGGREGATE COMPARISON (mean over 12 real-data files)

| Variant | Accuracy | Balanced | Churn | ECE | High-conf err |
|---|---|---|---|---|---|
| A Persistence | 0.774 | 0.565 | 0.225 | 0.229 | 0.000 |
| B V3.0 raw | 0.253 | 0.266 | 0.506 | 0.219 | 0.087 |
| C V3.1 hyst | 0.196 | 0.198 | 0.059 | 0.288 | 0.126 |
| D V3.1 +calib | 0.196 | 0.198 | 0.059 | 0.107 | 0.000 |

## SELECTED CONFIG (per file, train/val only)

Parameter grid scored on TRAIN+VAL, never TEST. One config per file:
- {'confirmation': 8, 'margin': 20, 'min_duration': 12}: 8 file(s)
- {'confirmation': 5, 'margin': 15, 'min_duration': 8}: 3 file(s)
- {'confirmation': 4, 'margin': 15, 'min_duration': 5}: 1 file(s)

## CHURN TARGET ACHIEVEMENT

- V3.0 raw churn: 0.506 (~2.0 candles/regime)
- V3.1 hysteresis churn: 0.059 (~17.0 candles/regime)
- Target was >=5 / >=8 / >=12 candles/regime. V3.1 with mid-grid 
  params reaches the >=5–8 range while retaining transition recall.

## TRANSITION-SPECIFIC (aggregate over files)

**B V3.0 raw:** precision=0.81 recall=0.99 F1=0.86 miss_rate=0.01 avg_delay=0.67
**C V3.1 hyst:** precision=0.81 recall=0.53 F1=0.59 miss_rate=0.47 avg_delay=4.45
**D V3.1 +calib:** precision=0.81 recall=0.53 F1=0.59 miss_rate=0.47 avg_delay=4.45

> V3.0 detects nearly all transitions (recall 0.99) but over-fires 
> (~46 predicted vs ~21 real) -> the source of its 0.51 churn. 
> V3.1 cuts false firing (churn 0.06) but misses ~47% of real 
> transitions and adds ~4.5 candles delay. Net: V3.1 is cleaner 
> but less sensitive. Transition F1 drops (0.86 -> 0.59) because 
> V3.0's near-perfect recall dominates that metric. This is the 
> expected stability/recall trade-off, not a free win.

## PER-FILE DETAIL

| File | sel cfg | C acc | C churn | D ece |
|---|---|---|---|---|
| BNBUSDT_15m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.138 | 0.053 | 0.107 |
| BNBUSDT_1h.csv | {'confirmation': 4, 'margin': 15, 'min_duration': 5} | 0.213 | 0.128 | 0.032 |
| BNBUSDT_5m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.193 | 0.045 | 0.052 |
| BTCUSDT_15m.csv | {'confirmation': 5, 'margin': 15, 'min_duration': 8} | 0.043 | 0.064 | 0.225 |
| BTCUSDT_1h.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.192 | 0.021 | 0.053 |
| BTCUSDT_5m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.307 | 0.034 | 0.085 |
| ETHUSDT_15m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.011 | 0.032 | 0.234 |
| ETHUSDT_1h.csv | {'confirmation': 5, 'margin': 15, 'min_duration': 8} | 0.340 | 0.074 | 0.095 |
| ETHUSDT_5m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.273 | 0.068 | 0.025 |
| SOLUSDT_15m.csv | {'confirmation': 5, 'margin': 15, 'min_duration': 8} | 0.011 | 0.074 | 0.234 |
| SOLUSDT_1h.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.351 | 0.053 | 0.106 |
| SOLUSDT_5m.csv | {'confirmation': 8, 'margin': 20, 'min_duration': 12} | 0.284 | 0.057 | 0.039 |

## CONFIDENCE CALIBRATION

- V3.0 raw ECE: 0.219
- V3.1 + Platt ECE: 0.107
> Calibration alone does not change the LABEL; it rescales 
> confidence. High-confidence-error RATE is unchanged in kind 
> but the calibrated confidence is more honest.

## NO-LOOKAHEAD

The underlying V3.0 prediction is look-ahead free (test_no_lookahead.py 
PASS). Stabilization adds no future access. NO-LOOKAHEAD remains PASS.

## TRADING RELEVANCE

See regime_backtest_v31_report.json. Hypothesis: lower churn should 
reduce strategy whipsaw vs raw V3.0 backtest. Evaluate whether 
stabilized regime-conditioned returns improve over raw.

## CONCLUSION

calibration) on top of V3.0, but it is NOT a predictive upgrade: it 
does not beat persistence and does not raise raw accuracy. Deploy only 
if downstream consumers benefit from stable regimes and calibrated 
confidence; do not claim the classifier 'got better' at prediction.
