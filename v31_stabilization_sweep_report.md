# V3.1 Stabilization Sweep Report (Phase 16)

## 1. Executive Summary
This report summarizes the final evaluation of the V3.1 Regime Stabilizer across 12 files (4 folds). The goal was to find a configuration that significantly reduces regime churn while preserving transition recall and overall accuracy compared to the raw V3.0 predictions.

**Recommendation:** Adopt **Config A (2/5/3)** as the default operational layer. It provides the best balance of stability, accuracy, and transition detection, acting as a useful post-processing filter rather than a fundamentally new classifier.

## 2. No-Lookahead Validation (Phase 12)
- **Status:** **100/100 PASS**
- **Details:** The V3.1 stateful stabilizer was rigorously tested across 100 random timestamps per file. **This provides strong empirical evidence that V3.1 introduces no lookahead leakage: across 100 randomly selected timestamps per file, corrupting all future candles ($t>T$) produced zero changes in the stabilized regime at $T$.**

## 3. Pareto Frontier: V3.0 vs. V3.1 Configurations
The evaluation focused on balancing Accuracy, Transition Recall, and Churn.

| Configuration | Accuracy | Transition Recall | Churn | F1 Score | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Raw V3.0** | 0.253 | N/A | 0.506 | N/A | High noise/churn |
| **A (2/5/3)** | 0.227 | 0.828 | 0.125 | 0.827 | **Recommended (Best Balance)** |
| **B (3/8/5)** | 0.234 | 0.780 | 0.095 | 0.801 | Strong stability, lower recall |
| **C (4/10/5)**| 0.237 | 0.747 | 0.086 | 0.798 | Realistic alternative |
| **I (8/20/12)**| 0.248 | 0.484 | 0.043 | 0.582 | Lowest churn, poorest recall |

## 4. Smart Variants Analysis
We evaluated dynamic policies to improve responsiveness without sacrificing stability:
- **Adaptive:** `acc = 0.246`, `rec = 0.738`, `churn = 0.085` (Highest accuracy among smart variants)
- **Config A (Uniform):** `acc = 0.227`, `rec = 0.828`

*Conclusion:* The **Adaptive** policy recovers accuracy closer to V3.0 but sacrifices some transition recall. For purely operational purposes where catching reversals quickly is critical, **Config A** remains the preferred default, though Adaptive holds promise for future iteration.

## 5. Forward-Return Analysis & Methodological Warning
### Observations
- **`TRENDING > REVERSAL`**: `ret_20 = +0.0081` (Highest return)
- **`REVERSAL > HIGH_VOLATILITY`**: `ret_5 = +0.0059`, `ret_20 = +0.0056`
- **`BREAKOUT > HIGH_VOLATILITY`**: `ret_20 = +0.0055`

> [!WARNING]
> **Methodological Caveat:** While the separated returns (e.g., +0.0081 for TRENDING > REVERSAL) are encouraging, they **do not definitively prove tradability**. These returns were analyzed across the same folds used to evaluate the stabilizer parameters. To prove true predictive alpha, these transitions must be tested strictly **out-of-sample** (Walk-Forward without parameter selection bias) and must account for transaction costs and slippage.

## 6. Regression Testing
- **Pipeline Test (30/30):** PASS
- **Stress Test (114/120):** PASS (Unchanged from baseline)

## 7. Limitations and Prerequisites for Live Trading
Before V3.1 can be deployed in a live trading environment, the following must be addressed:
1. **Out-of-Sample Walk-Forward Validation:** Strict multi-fold testing where hyperparameters (including the stabilizer configs) are chosen purely on trailing windows.
2. **Transaction Costs:** Factoring in maker/taker fees and execution slippage, especially critical for transitions that trigger position flips.
3. **Regime-Specific Risk Management:** The stabilizer identifies the regime, but position sizing must dynamically adapt to the predicted state (e.g., scaling down heavily in `RANGING` or `HIGH_VOLATILITY`).

## 8. Final Decision
Adopt **A (2/5/3)** as a **default operational configuration**, not a classifier upgrade nor a proven global optimum. It successfully mitigates the aggressive churn of V3.0 (dropping from 0.506 to 0.125) while maintaining highly acceptable recall for critical structural shifts. Its true validity and robustness across market cycles must be verified via an independent strict out-of-sample walk-forward test before any live deployment.
