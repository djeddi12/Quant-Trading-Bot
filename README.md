# 🚀 Quant Trading Bot - Phase 19

An institutional-grade quantitative trading bot built in Python. The system strictly separates Signal Generation, Risk Management, and Execution into isolated layers. Currently undergoing Phase 19 Live Demo/Paper validation on Binance.

## 🏗️ Architecture

1. **QuantEngine (V3.0):** Pure signal generation using OHLCV data. Evaluates technical parameters (EMA, RSI, ATR, ADX, Volume). *(Currently Frozen)*
2. **SmartStabilizer (V3.1):** An adaptive hysteresis policy layer that acts as a low-pass filter to eliminate raw signal churn and oscillation. *(Currently Frozen)*
3. **RiskAgent:** Evaluates system risk, limits exposure fractions based on regime confidence, and enforces max daily drawdowns.
4. **ExchangeRules:** Dynamically fetches and normalizes order quantities to comply with exchange `stepSize`, `minQty`, and `minNotional` constraints.
5. **ExecutionAgent:** Validates real-time order books. Rejects signals if the execution spread or cost multiplier exceeds strict thresholds.
6. **Reconciliation (In Progress):** Strict state management separating Exchange State (Source of Truth) from SQLite (Journal) and RAM (Runtime Cache).

## 🚀 Quick Start

1. Clone the repository.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy the environment template and add your Binance Demo API keys:
   ```bash
   cp .env.example .env
   ```
4. Run the Spot or Futures Daemons:
   ```bash
   python paper_adaptive_v19.py
   python futures_adaptive_v19.py
   ```

## 📊 Live Dashboard

We use `streamlit` for a read-only observability dashboard to track Phase 19 performance in real-time.

```bash
streamlit run dashboard.py
```

## ⚠️ Disclaimer

This is a quantitative engineering project currently in the testing phase. It uses Demo Exchange APIs. Do not use this in live production environments without rigorous statistical validation.
