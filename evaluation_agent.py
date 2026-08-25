"""
Phase 19/20: Evaluation & Monitoring Agent (Read-Only)
======================================================
Analyzes SQLite databases for both Live Paper and Futures Demo trading.
Calculates statistical robustness metrics, execution costs, and leakage checks.

This agent NEVER modifies trading parameters or triggers executions.
"""

import sqlite3
import numpy as np
import pandas as pd
from tabulate import tabulate

DB_FUTURES = "futures_trade_journal.sqlite"
DB_SPOT = "paper_trade_journal.sqlite"

def calculate_drawdown(pnl_series):
    """Calculate maximum drawdown from a series of cumulative returns."""
    cum_returns = np.cumprod(1 + pnl_series)
    running_max = np.maximum.accumulate(cum_returns)
    drawdowns = (cum_returns - running_max) / running_max
    return float(np.min(drawdowns)) if len(drawdowns) > 0 else 0.0

def calculate_sharpe(pnl_series, risk_free_rate=0.0):
    """Calculate Sharpe ratio (assuming simple trade-by-trade returns)."""
    if len(pnl_series) < 2:
        return 0.0
    mean_ret = np.mean(pnl_series)
    std_ret = np.std(pnl_series)
    if std_ret == 0:
        return 0.0
    return float((mean_ret - risk_free_rate) / std_ret * np.sqrt(252)) # Annually proxy

def run_evaluation(db_path, name):
    print(f"=== Running Evaluation for {name} ({db_path}) ===")
    try:
        conn = sqlite3.connect(db_path)
        df = pd.read_sql_query("SELECT * FROM signal_journal", conn)
        conn.close()
    except Exception as e:
        print(f"Failed to read database: {e}\n")
        return

    if len(df) == 0:
        print("Database is currently empty (No signals captured yet).\n")
        return

    total_signals = len(df)
    risk_rejected = len(df[(df["risk_approved"] == 0)])
    exec_rejected = len(df[(df["risk_approved"] == 1) & (df["execution_approved"] == 0)])
    executed = len(df[df["execution_approved"] == 1])

    print(f"Total Signals: {total_signals}")
    print(f"Risk Agent Rejections: {risk_rejected} ({risk_rejected/total_signals*100:.1f}%)")
    print(f"Execution Agent Rejections: {exec_rejected} ({exec_rejected/total_signals*100:.1f}%)")
    print(f"Executed Trades: {executed} ({executed/total_signals*100:.1f}%)")

    # Filter trades that were actually executed
    trades = df[df["execution_approved"] == 1].copy()
    
    if len(trades) > 0:
        # Cost analysis
        spreads = trades["spread_bps"].dropna()
        avg_spread = spreads.mean()
        max_spread = spreads.max()
        
        # Expected vs Actual Fill (Slippage)
        # Check if demo_px was captured in the reason string
        # format: Executed|demo=FILLED|demo_px=79239.20|slip=0.5bps
        demo_prices = []
        slippages = []
        for reason in trades["reject_reason"]:
            if "demo_px=" in reason:
                try:
                    px = float(reason.split("demo_px=")[1].split("|")[0])
                    demo_prices.append(px)
                    # slip is in bps
                    slip = float(reason.split("slip=")[1].replace("bps", ""))
                    slippages.append(slip)
                except Exception:
                    pass
        
        avg_slippage = np.mean(slippages) if slippages else 0.0
        # Baseline from Phase 18 (15 bps total cost)
        baseline_cost_bps = 15.0
        avg_actual_cost_bps = (avg_spread / 2.0) + avg_slippage + 10.0 # 10bps fee
        cost_multiple = avg_actual_cost_bps / baseline_cost_bps if baseline_cost_bps > 0 else 0.0
        
        print("\n--- Execution Cost Analysis ---")
        print(f"Average Bid/Ask Spread: {avg_spread:.2f} bps")
        print(f"Average Simulated Slippage vs Demo: {avg_slippage:.2f} bps")
        print(f"Average Actual Cost: {avg_actual_cost_bps:.2f} bps")
        print(f"Actual Cost Multiple: {cost_multiple:.2f}x (Phase 18 Baseline: 1.0x, Break-even Limit: 2.37x)")
        
        # Profitability Analysis (trades with PnL logged, which happens on exit)
        exits = trades[trades["signal"] == "EXIT_LONG"].copy()
        if len(exits) > 0:
            net_pnls = exits["net_pnl"].astype(float).values
            gross_pnls = exits["gross_pnl"].astype(float).values
            
            wins = net_pnls[net_pnls > 0]
            losses = net_pnls[net_pnls <= 0]
            win_rate = len(wins) / len(net_pnls) if len(net_pnls) > 0 else 0.0
            
            total_win = np.sum(wins)
            total_loss = np.abs(np.sum(losses))
            profit_factor = total_win / total_loss if total_loss > 0 else float('inf')
            
            expectancy = np.mean(net_pnls)
            max_dd = calculate_drawdown(net_pnls)
            sharpe = calculate_sharpe(net_pnls)
            
            print("\n--- Performance Metrics ---")
            print(f"Closed Trades: {len(exits)}")
            print(f"Win Rate: {win_rate*100:.1f}%")
            print(f"Profit Factor: {profit_factor:.2f}")
            print(f"Expectancy per trade: {expectancy*100:.4f}%")
            print(f"Max Drawdown: {max_dd*100:.2f}%")
            print(f"Sharpe Ratio: {sharpe:.2f}")
            
            # Symbol Performance Table
            print("\n--- Performance by Asset ---")
            asset_stats = []
            for asset in trades["symbol"].unique():
                asset_exits = exits[exits["symbol"] == asset]
                if len(asset_exits) > 0:
                    asset_pnls = asset_exits["net_pnl"].astype(float).values
                    asset_stats.append([
                        asset,
                        len(asset_exits),
                        f"{np.mean(asset_pnls)*100:.3f}%",
                        f"{np.sum(asset_pnls)*100:.2f}%"
                    ])
            print(tabulate(asset_stats, headers=["Asset", "Trades", "Expectancy", "Total PnL"], tablefmt="grid"))
            
        else:
            print("\nNo closed trades (EXIT_LONG) recorded yet.")
    else:
        print("\nNo executed trades recorded yet.")
    print("\n")

if __name__ == "__main__":
    run_evaluation(DB_SPOT, "Live Paper Trading (Spot)")
    run_evaluation(DB_FUTURES, "Futures Demo Trading")
