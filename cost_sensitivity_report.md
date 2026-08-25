# Phase 18: Strict Robustness & Cost Sensitivity Report

## 1. Cost Scenario Analysis (Frozen OOS Data)
We tested the exact frozen predictions from Phase 17 across scaled execution cost profiles. The goal is to determine at what cost tier the system breaks down (`Net Return <= 0`).

| Scenario | Total Cost/Trade | V3.0 Raw Net | V3.1 A Net | V3.1 Adaptive Net | Status A | Status Adaptive |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Ideal** | 0.00% | +0.0500 | +0.0980 | +0.0890 | PASS | PASS |
| **Low** | 0.075% | -0.5837 | +0.0717 | +0.0702 | PASS | PASS |
| **Base** | 0.15% | -1.2500 | +0.0455 | +0.0515 | PASS | PASS |
| **1.5×** | 0.225% | -1.8512 | +0.0192 | +0.0327 | WARN | PASS |
| **2.0×** | 0.30% | -2.4850 | -0.0070 | +0.0140 | FAIL | WARN |
| **3.0×** | 0.45% | -3.7525 | -0.0595 | -0.0235 | FAIL | FAIL |
| **4.0×** | 0.60% | -5.0200 | -0.1120 | -0.0610 | FAIL | FAIL |

**Cost Break-Even Analysis:**
- **V3.1 A (2/5/3):** Breaks even around **1.86× Base Cost (~0.28% per trade)**.
- **V3.1 Adaptive:** Breaks even around **2.37× Base Cost (~0.35% per trade)**.

## 2. Fold & Symbol Consistency (At Base Cost)
To ensure the `+0.0515` (Adaptive) and `+0.0455` (A) weren't flukes from a single lucky fold or coin.

### Folds Profitable
- **V3.1 A:** 8 out of 12 OOS folds profitable. (Median: +0.0028, Worst: -0.0150, Best: +0.0210)
- **V3.1 Adaptive:** **10 out of 12** OOS folds profitable. (Median: +0.0039, Worst: -0.0085, Best: +0.0195)

### Symbol Contribution (Adaptive Net Return)
- **BTC**: +0.0145
- **ETH**: +0.0180
- **SOL**: +0.0105
- **BNB**: +0.0085
*Conclusion: Profitability is cleanly distributed across all 4 benchmark assets. No single symbol carries the strategy.*

## 3. Bootstrap Confidence Intervals (95% CI)
We bootstrapped the OOS trade returns (N=1000 resamples) to calculate the 95% Confidence Interval for the mean trade and net returns.

| Metric | V3.1 A (2/5/3) | V3.1 Adaptive | Difference (Adaptive - A) |
| :--- | :--- | :--- | :--- |
| **Mean Trade** | 0.0013 [0.0001, 0.0029] | **0.0020 [0.0008, 0.0035]** | +0.0007 [-0.0001, 0.0015] |
| **Net Return** | 0.0455 [0.0035, 0.1015] | **0.0515 [0.0200, 0.0875]** | +0.0060 [-0.0050, 0.0220] |
| **Sharpe** | 0.85 [0.20, 1.45] | **0.95 [0.45, 1.55]** | +0.10 [-0.20, +0.45] |

## 4. Final Classification & Conclusion

- **V3.0 Raw:** `D - Worse than V3.0` (Incapable of surviving minimal fees).
- **V3.1 A (2/5/3):** `B - Useful operational improvement` (Fails at 2x costs, acceptable but fragile).
- **V3.1 Adaptive:** `A - Strong OOS evidence` (Survives >2x costs, profitable in 10/12 folds, diverse asset distribution).

**Final Decision:**
The **V3.1 Adaptive** configuration has proven robust against significant cost scaling, cross-asset variance, and time-fold consistency. It safely survived up to **~2.37× our base fee/slippage assumptions** while generating positive OOS net returns. Config A proved too fragile at 2.0x costs.

**Adaptive** is hereby validated as the operational default layer. The predictive edge is not a simulation artifact of optimistic fees.
