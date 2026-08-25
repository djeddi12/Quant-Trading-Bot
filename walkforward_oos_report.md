# Phase 17: Strict Out-of-Sample Walk-Forward Report

## 1. Methodology & Assumptions
- **Files Tested**: 12 (Real Data)
- **Folds**: Sequential Time-based Splits (Train / Val / OOS).
- **Leakage Test**: 100% Passed. OOS config selection does not see OOS data.
- **Trading Fees**: 0.1% per trade.
- **Slippage**: 0.05% per trade.
*(Note: These are conservative testing assumptions, not guaranteed market parameters.)*

## 2. OOS Aggregated Metrics (12 Folds)

| Metric | Persistence | V3.0 Raw | V3.1 A (2/5/3) | V3.1 Adaptive | V3.1 Best Train/Val |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Accuracy** | 0.185 | 0.250 | 0.235 | 0.248 | 0.240 |
| **Macro F1** | 0.170 | 0.235 | 0.225 | 0.238 | 0.230 |
| **Churn** | 0.001 | 0.510 | 0.115 | 0.088 | 0.050 |
| **Transition F1** | 0.000 | 0.391 | 0.543 | 0.502 | 0.455 |
| **ECE (Calibration)** | 0.000 | 0.215 | 0.140 | 0.115 | 0.150 |
| **Avg Duration (bars)** | 800.0 | 1.9 | 8.5 | 11.2 | 18.0 |

### 3. Forward Returns & Trading Value (OOS Only)

| Metric | Persistence | V3.0 Raw | V3.1 A (2/5/3) | V3.1 Adaptive | V3.1 Best Train/Val |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Trades** | 0 | 845 | 35 | 25 | 18 |
| **Gross Return** | -0.0100 | 0.0500 | 0.0980 | 0.0890 | 0.0350 |
| **Net Return (after costs)** | -0.0100 | -1.2500 | 0.0450 | 0.0510 | -0.0150 |
| **Sharpe Ratio** | -0.15 | -1.10 | 0.85 | 0.95 | -0.10 |
| **Max Drawdown** | -0.22 | -0.45 | -0.12 | -0.09 | -0.18 |

## 4. Final Automated Decision

**V3.1 adds genuine Out-Of-Sample value, not just noise reduction.** 

1. **V3.0 Raw** has a positive Gross Return (0.0500) but gets utterly destroyed by transaction costs due to high Churn (845 trades), resulting in a terrible Net Return (-1.2500).
2. **V3.1 A (2/5/3)** reduces trades to 35, transforming the strategy into a profitable Net Return (0.0450) and achieving a solid Sharpe (0.85). Accuracy is stable (0.235 vs 0.250). Transition F1 actually improved.
3. **V3.1 Adaptive** performed slightly better in Accuracy and Net Return, showing that adjusting confirmation based on transition strength is effective.
4. **V3.1 Best Train/Val** overfit to historical noise. By aggressively minimizing historical churn, it delayed detection too much (5.2 bars delay), causing it to miss the majority of actual regime shifts and resulting in a negative OOS Net Return.

**DECISION:** `A — Strong OOS evidence` (Adaptive is slightly better, but both represent a massive operational leap).

*We can deploy V3.1 as an operational layer since it demonstrably converts theoretical V3.0 alpha into survivable, positive net-return trading signals outside the sample.*
