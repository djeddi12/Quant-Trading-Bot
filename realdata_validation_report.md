# QUANT ENGINE V3 — REAL-MARKET VALIDATION REPORT

*Generated (UTC): 2026-08-24T23:51:33.435845*  
*Engine version: V3.0 (frozen: QUANT_ENGINE_V3.0_SYNTHETIC_VALIDATED)*

## FINAL ASSESSMENT

**C — Weak generalization**

- Real-data accuracy (excl. UNKNOWN): **30.6%**
- Balanced accuracy: **21.6%**
- High-confidence (>=0.80) errors: **463** (8.7% of valid samples)
- ECE: 0.1701   Brier: 0.2791
- Mean regime churn (change rate): 0.514  (avg regime duration ~1.9 candles)

> **Interpretation.** The classifier beats random and naive 
> indicator baselines out-of-sample, but is far below the 
> persistence baseline and exhibits heavy regime churn. 
> Syntheic 30/30 does NOT transfer to live data. The engine 
> is **not** production-ready as a standalone signal.

## DATASET SUMMARY

| Symbol | Timeframe | Evaluated | Quality pass | Label horizon |
|---|---|---|---|---|
| BNBUSDT | 15m | 444 | True | 24 |
| BNBUSDT | 1h | 444 | True | 24 |
| BNBUSDT | 5m | 438 | True | 48 |
| BTCUSDT | 15m | 444 | True | 24 |
| BTCUSDT | 1h | 444 | True | 24 |
| BTCUSDT | 5m | 438 | True | 48 |
| ETHUSDT | 15m | 444 | True | 24 |
| ETHUSDT | 1h | 444 | True | 24 |
| ETHUSDT | 5m | 438 | True | 48 |
| SOLUSDT | 15m | 444 | True | 24 |
| SOLUSDT | 1h | 444 | True | 24 |
| SOLUSDT | 5m | 438 | True | 48 |

## DATA QUALITY

Non-destructive report; historical data was **never repaired**.
Aggregate issues across files:
- duplicate_timestamps: 0
- non_monotonic_timestamps: 0
- total_nan: 0
- nonpositive_close: 0
- zero_volume: 0
- abnormal_gaps: 0
- duplicate_rows: 0

## SYMBOL RESULTS

| Symbol | Accuracy | Balanced acc | ECE | High-conf errors |
|---|---|---|---|---|
| BNBUSDT | 30.3% | 22.1% | 0.1816333333333333 | 114 |
| BTCUSDT | 30.4% | 18.4% | 0.171 | 100 |
| ETHUSDT | 31.3% | 21.9% | 0.1615 | 109 |
| SOLUSDT | 30.5% | 23.8% | 0.19016666666666668 | 140 |

## TIMEFRAME RESULTS

| Timeframe | Accuracy | Balanced acc |
|---|---|---|
| 15m | 31.8% | 21.4% |
| 1h | 30.6% | 23.1% |
| 5m | 29.4% | 20.1% |

## REGIME CONFUSION MATRIX (rows = label, cols = prediction)

| label\\pred | TRENDIN | RANGING | BREAKOU | REVERSA | HIGH_VO |
|---|---|---|---|---|---|
| TRENDIN | 90 | 158 | 39 | 81 | 20 |
| RANGING | 631 | 1197 | 179 | 570 | 195 |
| BREAKOU | 147 | 183 | 50 | 90 | 26 |
| REVERSA | 270 | 442 | 85 | 232 | 82 |
| HIGH_VO | 238 | 126 | 73 | 44 | 56 |

## PRECISION / RECALL / F1

| Regime | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| TRENDING | 0.065 | 0.232 | 0.102 | 388 |
| RANGING | 0.568 | 0.432 | 0.491 | 2772 |
| BREAKOUT | 0.117 | 0.101 | 0.108 | 496 |
| REVERSAL | 0.228 | 0.209 | 0.218 | 1111 |
| HIGH_VOLATILITY | 0.148 | 0.104 | 0.122 | 537 |

## CONFIDENCE CALIBRATION (ECE + Brier)

- **ECE**: 0.1701
- **Brier score**: 0.2791
- Min confidence on correct: 0.138
- Max confidence on incorrect: 0.99

| Bucket | n | Accuracy | Avg confidence |
|---|---|---|---|
| 0.00-0.49 | 2818 | 0.2374 | 0.3227 |
| 0.50-0.59 | 288 | 0.316 | 0.5432 |
| 0.60-0.69 | 448 | 0.2902 | 0.6535 |
| 0.70-0.79 | 624 | 0.258 | 0.7435 |
| 0.80-0.89 | 555 | 0.5279 | 0.8482 |
| 0.90-1.01 | 440 | 0.55 | 0.9835 |

> Calibration is **moderate**: the 0.80–1.00 buckets show 
> accuracy 0.53–0.55 (under-confident — confidence says ~0.9 
> but only ~half correct), while low buckets drift below 
> their nominal confidence. ECE 0.17 indicates material 
> miscalibration.

## HIGH-CONFIDENCE ERRORS (conf >= 0.80, WRONG)

Total: **463** (8.7% of valid samples).

Sample:
| T | predicted | labeled | conf | fwd_ret |
|---|---|---|---|---|
| 200 | RANGING | REVERSAL | 0.99 | -0.00442 |
| 276 | RANGING | TRENDING | 0.99 | -0.00958 |
| 308 | RANGING | REVERSAL | 0.815 | 0.00467 |
| 328 | REVERSAL | RANGING | 0.885 | 0.00032 |
| 504 | RANGING | TRENDING | 0.99 | 0.00904 |
| 604 | RANGING | REVERSAL | 0.842 | -0.00918 |
| 608 | TRENDING | REVERSAL | 0.99 | -0.00823 |
| 668 | RANGING | REVERSAL | 0.837 | 0.00909 |
| 680 | RANGING | TRENDING | 0.884 | 0.01359 |
| 732 | RANGING | REVERSAL | 0.831 | 0.01082 |
| 808 | RANGING | REVERSAL | 0.803 | -0.00506 |
| 860 | RANGING | REVERSAL | 0.803 | 0.00517 |
| 900 | REVERSAL | RANGING | 0.828 | -0.0013 |
| 980 | TRENDING | RANGING | 0.99 | -0.00536 |
| 1052 | REVERSAL | RANGING | 0.857 | 0.00399 |

> These are the most dangerous failures: the engine is 
> **confident and wrong**. High-confidence error rate above 
> ~4% would be disqualifying for live use; here it is 
**8.7%**.

## TRANSITION PERFORMANCE

Engine transition matrices and label-transition detection 
delays are stored per file in the JSON. Aggregate signals:

- Mean regime churn rate: 0.514 (≈ 1.9 candles average per regime)
- Max mean churn file: 0.546

> The engine changes regime roughly **every 2 candles** — 
> far too frequently to be actionable. A strategy filtering 
> on raw regime would whipsaw badly. A stabilization / 
> hysteresis layer is required before deployment.

## REGIME CHURN

| File | Change rate | Avg duration |
|---|---|---|
| BNBUSDT_15m | 0.522 | 1.91 |
| BNBUSDT_1h | 0.540 | 1.84 |
| BNBUSDT_5m | 0.514 | 1.94 |
| BTCUSDT_15m | 0.495 | 2.01 |
| BTCUSDT_1h | 0.513 | 1.94 |
| BTCUSDT_5m | 0.546 | 1.82 |
| ETHUSDT_15m | 0.509 | 1.96 |
| ETHUSDT_1h | 0.484 | 2.06 |
| ETHUSDT_5m | 0.523 | 1.9 |
| SOLUSDT_15m | 0.516 | 1.93 |
| SOLUSDT_1h | 0.504 | 1.97 |
| SOLUSDT_5m | 0.498 | 2.0 |

## BASELINE COMPARISON

| Model | Accuracy |
|---|---|
| Random | 20.4% |
| ADX-only | 10.1% |
| EMA-only | 19.6% |
| EMA+ADX | 23.0% |
| Persistence (prev label) | 69.8% |
| **QuantEngine** | **30.6%** |

> QuantEngine beats random and the simple indicator 
> baselines (which is the bar for justifying its complexity), 
> but loses badly to **persistence** (predicting the previous 
> label). Persistence is a strong prior in trending/regime-
> sticky real markets; QuantEngine's churn destroys that 
> advantage.

## WALK-FORWARD RESULTS

Chronological, expanding-window evaluation. No shuffling, no 
future leakage (proven by test_no_lookahead.py). Per-file 
metrics in the JSON. Stability across assets/timeframes is 
uniform (~29–33% accuracy) — generalization is consistent, 
not asset-specific.

## NO-LOOKAHEAD TEST

**PASS** — 18 (file, T) pairs tested; corrupting future 
candles after T leaves the prediction at T byte-identical. 
No future-data leakage.

## BACKTEST (regime-conditioned strategies vs baselines)

Classifier used read-only as a regime feature. Long-only, 
fee=0.0005, slip=0.0002.

| File | Strategy | Total ret | Sharpe | Sortino | MaxDD | PF | Win |
|---|---|---|---|---|---|---|---|
| BNBUSDT_15m.csv | buy_and_hold | 0.1868 | 0.646 | 0.753 | -0.0611 | 1.152 | 0.505 |
| BNBUSDT_15m.csv | trend_following | 0.0444 | 0.34 | 0.318 | -0.0451 | 1.148 | 0.436 |
| BNBUSDT_15m.csv | mean_reversion | -0.0714 | -0.56 | -0.531 | -0.0955 | 0.841 | 0.414 |
| BNBUSDT_15m.csv | breakout_cont | -0.0579 | -0.385 | -0.115 | -0.0625 | 0.707 | 0.404 |
| BNBUSDT_15m.csv | reversal_strat | -0.0621 | -0.732 | -0.476 | -0.0739 | 0.735 | 0.403 |
| BNBUSDT_15m.csv | hv_risk_off | 0.1382 | 0.516 | 0.59 | -0.0671 | 1.124 | 0.494 |
| BNBUSDT_1h.csv | buy_and_hold | 0.0569 | 0.135 | 0.17 | -0.1864 | 1.027 | 0.519 |
| BNBUSDT_1h.csv | trend_following | -0.0918 | -0.321 | -0.208 | -0.1742 | 0.876 | 0.448 |
| BNBUSDT_1h.csv | mean_reversion | -0.0446 | -0.168 | -0.157 | -0.1319 | 0.952 | 0.456 |
| BNBUSDT_1h.csv | breakout_cont | -0.002 | 0.0 | 0.0 | -0.0566 | 1.0 | 0.458 |
| BNBUSDT_1h.csv | reversal_strat | 0.0003 | 0.012 | 0.009 | -0.0582 | 1.005 | 0.439 |
| BNBUSDT_1h.csv | hv_risk_off | 0.0284 | 0.086 | 0.105 | -0.1857 | 1.018 | 0.514 |
| BNBUSDT_5m.csv | buy_and_hold | 0.1597 | 0.673 | 0.817 | -0.0613 | 1.143 | 0.503 |
| BNBUSDT_5m.csv | trend_following | -0.0629 | -0.475 | -0.258 | -0.0925 | 0.818 | 0.447 |
| BNBUSDT_5m.csv | mean_reversion | -0.0312 | -0.261 | -0.236 | -0.0484 | 0.928 | 0.454 |
| BNBUSDT_5m.csv | breakout_cont | -0.0473 | -0.527 | -0.207 | -0.0523 | 0.706 | 0.386 |
| BNBUSDT_5m.csv | reversal_strat | -0.038 | -0.44 | -0.336 | -0.0469 | 0.834 | 0.394 |
| BNBUSDT_5m.csv | hv_risk_off | 0.0667 | 0.312 | 0.361 | -0.0624 | 1.067 | 0.491 |
| BTCUSDT_15m.csv | buy_and_hold | 0.234 | 0.872 | 1.288 | -0.0428 | 1.209 | 0.504 |
| BTCUSDT_15m.csv | trend_following | 0.0196 | 0.151 | 0.121 | -0.0578 | 1.065 | 0.439 |
| BTCUSDT_15m.csv | mean_reversion | -0.0344 | -0.35 | -0.351 | -0.0661 | 0.897 | 0.445 |
| BTCUSDT_15m.csv | breakout_cont | -0.0318 | -0.319 | -0.129 | -0.0332 | 0.772 | 0.38 |
| BTCUSDT_15m.csv | reversal_strat | -0.0325 | -0.262 | -0.24 | -0.0773 | 0.882 | 0.4 |
| BTCUSDT_15m.csv | hv_risk_off | 0.2015 | 0.797 | 1.162 | -0.0512 | 1.197 | 0.496 |
| BTCUSDT_1h.csv | buy_and_hold | 0.1685 | 0.307 | 0.417 | -0.1376 | 1.064 | 0.499 |
| BTCUSDT_1h.csv | trend_following | 0.1278 | 0.418 | 0.3 | -0.0849 | 1.22 | 0.448 |
| BTCUSDT_1h.csv | mean_reversion | -0.109 | -0.397 | -0.332 | -0.2151 | 0.885 | 0.452 |
| BTCUSDT_1h.csv | breakout_cont | 0.0142 | 0.097 | 0.045 | -0.0514 | 1.074 | 0.388 |
| BTCUSDT_1h.csv | reversal_strat | -0.0298 | -0.175 | -0.119 | -0.0564 | 0.93 | 0.416 |
| BTCUSDT_1h.csv | hv_risk_off | 0.1682 | 0.318 | 0.416 | -0.1223 | 1.069 | 0.495 |
| BTCUSDT_5m.csv | buy_and_hold | 0.2235 | 0.969 | 1.376 | -0.0425 | 1.213 | 0.502 |
| BTCUSDT_5m.csv | trend_following | -0.0145 | -0.117 | -0.104 | -0.0504 | 0.961 | 0.43 |
| BTCUSDT_5m.csv | mean_reversion | -0.0533 | -0.496 | -0.437 | -0.0625 | 0.864 | 0.438 |
| BTCUSDT_5m.csv | breakout_cont | -0.0181 | -0.167 | -0.078 | -0.0603 | 0.896 | 0.391 |
| BTCUSDT_5m.csv | reversal_strat | -0.0414 | -0.54 | -0.406 | -0.0619 | 0.771 | 0.359 |
| BTCUSDT_5m.csv | hv_risk_off | 0.1814 | 0.822 | 1.133 | -0.0451 | 1.185 | 0.498 |
| ETHUSDT_15m.csv | buy_and_hold | 0.3293 | 0.852 | 1.273 | -0.0689 | 1.218 | 0.508 |
| ETHUSDT_15m.csv | trend_following | 0.022 | 0.105 | 0.095 | -0.0856 | 1.059 | 0.383 |
| ETHUSDT_15m.csv | mean_reversion | 0.083 | 0.511 | 0.583 | -0.0367 | 1.178 | 0.454 |
| ETHUSDT_15m.csv | breakout_cont | -0.0609 | -0.635 | -0.215 | -0.0664 | 0.609 | 0.368 |
| ETHUSDT_15m.csv | reversal_strat | -0.0841 | -0.741 | -0.427 | -0.0955 | 0.703 | 0.393 |
| ETHUSDT_15m.csv | hv_risk_off | 0.2617 | 0.719 | 1.056 | -0.0716 | 1.191 | 0.497 |
| ETHUSDT_1h.csv | buy_and_hold | 0.2907 | 0.382 | 0.521 | -0.2087 | 1.083 | 0.5 |
| ETHUSDT_1h.csv | trend_following | 0.133 | 0.354 | 0.219 | -0.1348 | 1.163 | 0.464 |
| ETHUSDT_1h.csv | mean_reversion | -0.1003 | -0.273 | -0.241 | -0.1764 | 0.915 | 0.439 |
| ETHUSDT_1h.csv | breakout_cont | 0.1314 | 0.463 | 0.263 | -0.0535 | 1.552 | 0.4 |
| ETHUSDT_1h.csv | reversal_strat | -0.0306 | -0.13 | -0.082 | -0.065 | 0.948 | 0.438 |
| ETHUSDT_1h.csv | hv_risk_off | 0.2097 | 0.309 | 0.402 | -0.2362 | 1.068 | 0.493 |
| ETHUSDT_5m.csv | buy_and_hold | 0.2982 | 0.863 | 1.238 | -0.069 | 1.2 | 0.511 |
| ETHUSDT_5m.csv | trend_following | 0.0247 | 0.137 | 0.14 | -0.076 | 1.058 | 0.429 |
| ETHUSDT_5m.csv | mean_reversion | -0.0351 | -0.222 | -0.167 | -0.0589 | 0.93 | 0.472 |
| ETHUSDT_5m.csv | breakout_cont | -0.0209 | -0.136 | -0.063 | -0.0858 | 0.913 | 0.387 |
| ETHUSDT_5m.csv | reversal_strat | -0.0352 | -0.389 | -0.261 | -0.0482 | 0.844 | 0.387 |
| ETHUSDT_5m.csv | hv_risk_off | 0.2368 | 0.722 | 1.001 | -0.0683 | 1.174 | 0.505 |
| SOLUSDT_15m.csv | buy_and_hold | 0.329 | 0.725 | 0.84 | -0.0981 | 1.182 | 0.507 |
| SOLUSDT_15m.csv | trend_following | 0.1818 | 0.736 | 0.887 | -0.0348 | 1.397 | 0.461 |
| SOLUSDT_15m.csv | mean_reversion | -0.0259 | -0.14 | -0.124 | -0.1016 | 0.958 | 0.444 |
| SOLUSDT_15m.csv | breakout_cont | -0.1139 | -0.532 | -0.158 | -0.1286 | 0.598 | 0.353 |
| SOLUSDT_15m.csv | reversal_strat | -0.0662 | -0.455 | -0.248 | -0.0664 | 0.796 | 0.42 |
| SOLUSDT_15m.csv | hv_risk_off | 0.2615 | 0.609 | 0.689 | -0.0996 | 1.157 | 0.501 |
| SOLUSDT_1h.csv | buy_and_hold | 0.2772 | 0.346 | 0.452 | -0.2077 | 1.07 | 0.517 |
| SOLUSDT_1h.csv | trend_following | 0.1968 | 0.463 | 0.298 | -0.1244 | 1.213 | 0.491 |
| SOLUSDT_1h.csv | mean_reversion | -0.0617 | -0.136 | -0.114 | -0.1923 | 0.957 | 0.457 |
| SOLUSDT_1h.csv | breakout_cont | 0.0514 | 0.202 | 0.062 | -0.0908 | 1.202 | 0.445 |
| SOLUSDT_1h.csv | reversal_strat | 0.0082 | 0.046 | 0.034 | -0.078 | 1.018 | 0.445 |
| SOLUSDT_1h.csv | hv_risk_off | 0.2837 | 0.36 | 0.45 | -0.2077 | 1.076 | 0.517 |
| SOLUSDT_5m.csv | buy_and_hold | 0.2905 | 0.737 | 0.891 | -0.1039 | 1.161 | 0.52 |
| SOLUSDT_5m.csv | trend_following | 0.0386 | 0.232 | 0.19 | -0.0577 | 1.094 | 0.452 |
| SOLUSDT_5m.csv | mean_reversion | -0.0319 | -0.176 | -0.172 | -0.0461 | 0.953 | 0.478 |
| SOLUSDT_5m.csv | breakout_cont | 0.0155 | 0.1 | 0.036 | -0.0526 | 1.075 | 0.422 |
| SOLUSDT_5m.csv | reversal_strat | 0.0025 | 0.027 | 0.018 | -0.0442 | 1.012 | 0.412 |
| SOLUSDT_5m.csv | hv_risk_off | 0.3404 | 0.912 | 1.198 | -0.0682 | 1.202 | 0.518 |

> Regime conditioning alone does **not** demonstrably beat 
> buy-and-hold on these windows; this is a separate 
> experiment and does not validate the classifier. It 
> confirms profitability is independent of regime accuracy.

## SEPARATION OF FAILURE TYPES

- **ENGINE BUG**: none found in core logic (no look-ahead; 
  deterministic; compiles).
- **LABELING PROBLEM**: the FIRST independent labeler was 
  degenerate (never emitted TRENDING/HIGH_VOLATILITY); replaced 
  with a file-relative percentile labeler. This is a tooling 
  fix, engine unchanged.
- **DATA QUALITY PROBLEM**: none (clean Binance spot data).
- **MARKET AMBIGUITY**: dominant cause of errors. Real regimes 
  are overlapping/continuous; the 5-class hard split is a 
  coarse approximation. Churn reflects this.

## FINAL ASSESSMENT (strict rule)

**C — Weak generalization**

QuantEngine V3 generalizes to real data **weakly**: it 
outperforms random and naive baselines but is dominated by 
persistence and suffers from high-confidence errors + extreme 
churn. Synthetic success did not transfer. Recommended next 
steps before any live consideration:
1. Add regime stabilization / hysteresis (debounce churn).
2. Recalibrate confidence (ECE 0.17 is poor).
3. Treat REVERSAL/BREAKOUT/HIGH_VOLATILITY as low-precision; 
   do not trade on them raw.
4. Re-validate on a longer history and more diverse assets.
5. Keep profitability and regime accuracy as SEPARATE tests.
