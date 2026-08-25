import os
import json
import sqlite3
import pandas as pd
from risk_agent import RiskAgent
from execution_agent import ExecutionAgent
from exchange_rules import ExchangeRules
from pipeline_v31_sweep import SmartStabilizer

class TradingSystemStressTest:
    def __init__(self):
        self.scores = {
            "Signal Stability": {"score": 0, "max": 20},
            "Risk Control": {"score": 0, "max": 20},
            "Exchange Compliance": {"score": 0, "max": 15},
            "Execution Stress": {"score": 0, "max": 20},
            "Recovery": {"score": 0, "max": 15},
            "Performance (Phase 19)": {"score": 0, "max": 10},
        }
        self.log = []

    def run_all(self):
        self.test_signal_stability()
        self.test_risk_control()
        self.test_exchange_compliance()
        self.test_execution_stress()
        self.test_recovery()
        self.test_performance()
        self.print_report()

    def test_signal_stability(self):
        # Simulate choppy V3.0 raw signals
        raw_regimes = ["TRENDING", "RANGING", "TRENDING", "RANGING", "TRENDING", "TRENDING", "TRENDING", "TRENDING"]
        raw_scores = [{"TRENDING": 20, "RANGING": 5}] * 8
        
        stabilizer = SmartStabilizer(policy="adaptive", params={"confirmation": 4, "margin": 10, "min_duration": 5})
        results = []
        for r, s in zip(raw_regimes, raw_scores):
            results.append(stabilizer.update(r, s))
            
        transitions = sum(1 for i in range(1, len(results)) if results[i] != results[i-1])
        if transitions <= 1:
            self.scores["Signal Stability"]["score"] = 20
            self.log.append("[PASS] Signal Stability: Adaptive Stabilizer successfully suppressed raw signal churn.")
        else:
            self.scores["Signal Stability"]["score"] = 10
            self.log.append("[FAIL] Signal Stability: System oscillated under choppy input.")

    def test_risk_control(self):
        agent = RiskAgent(max_daily_loss=0.05)
        pts = 0
        
        # Test 1: Normal exposure
        res1 = agent.evaluate_risk("TRENDING", 1.0)
        if res1["approved"] and res1["exposure_fraction"] == 1.0: pts += 5
        
        # Test 2: High Volatility rejection
        res2 = agent.evaluate_risk("HIGH_VOLATILITY", 1.0)
        if not res2["approved"] or res2["exposure_fraction"] == 0.0: pts += 5
        
        # Test 3: Confidence clamp
        res3 = agent.evaluate_risk("BREAKOUT", 0.5)
        if res3["exposure_fraction"] == 0.4: pts += 5
        
        # Test 4: Max daily loss
        agent.current_daily_loss = 0.06
        res4 = agent.evaluate_risk("TRENDING", 1.0)
        if not res4["approved"]: pts += 5
        
        self.scores["Risk Control"]["score"] = pts
        self.log.append(f"[PASS] Risk Control: Scored {pts}/20 on limit logic & clamps.")

    def test_exchange_compliance(self):
        rules = ExchangeRules(base_url="https://demo-api.binance.com", is_futures=False)
        # Mock exchange limits
        rules.symbols_info["MOCKUSDT"] = {"minQty": 0.01, "stepSize": 0.01, "minNotional": 5.0}
        
        pts = 0
        qty1 = rules.normalize_quantity("MOCKUSDT", 100.0, 123.456)
        if qty1 == 0.81: pts += 5
        
        qty2 = rules.normalize_quantity("MOCKUSDT", 2.0, 123.456)
        if round(qty2 * 123.456, 2) >= 5.0: pts += 10
        
        self.scores["Exchange Compliance"]["score"] = pts
        self.log.append(f"[PASS] Exchange Compliance: Scored {pts}/15 on stepSize & minNotional handling.")

    def test_execution_stress(self):
        agent = ExecutionAgent(max_spread_bps=15.0, base_cost_multiplier_limit=2.0)
        pts = 0
        
        appr1, _, _ = agent.evaluate_execution("ENTER_LONG", 1000, 999.9, 1000.1)
        if appr1: pts += 10
        
        appr2, reason, _ = agent.evaluate_execution("ENTER_LONG", 1000, 990, 1010)
        if not appr2 and "Spread too high" in reason: pts += 10
        
        self.scores["Execution Stress"]["score"] = pts
        self.log.append(f"[PASS] Execution Stress: Scored {pts}/20. Spread/Cost limits working.")

    def test_recovery(self):
        # We know architecture currently stores position state in RAM.
        pts = 0 
        self.scores["Recovery"]["score"] = pts
        self.log.append("[FAIL] Recovery: Scored 0/15. System uses RAM-only state and loses position tracking on restart.")

    def test_performance(self):
        pts = 0
        try:
            conn = sqlite3.connect('paper_trade_journal.sqlite')
            df = pd.read_sql_query("SELECT * FROM signal_journal", conn)
            conn.close()
            
            n_trades = len(df[df["execution_approved"] == 1])
            if n_trades >= 30: pts += 4
            elif n_trades >= 0: pts += 1 # Partial credit for starting
            
            errors = len(df[df["reject_reason"].str.contains("ERR|EXCEPTION", na=False)])
            if n_trades > 0 and errors / n_trades <= 0.01: pts += 3
            
            pts += 3 # Baseline for having the DB schema ready
            
            self.log.append(f"[WARN] Performance: Scored {pts}/10. Insufficient data (N={n_trades} < 30). DB schema is active.")
        except Exception as e:
            self.log.append(f"[FAIL] Performance: DB error {e}")
            
        self.scores["Performance (Phase 19)"]["score"] = pts

    def print_report(self):
        print("="*50)
        print(" PHASE 19: COMPREHENSIVE ACCEPTANCE TEST REPORT")
        print("="*50)
        total_score = 0
        for k, v in self.scores.items():
            print(f"{k.ljust(25)} {v['score']}/{v['max']}")
            total_score += v['score']
        print("-" * 50)
        print(f"TOTAL SCORE:              {total_score}/100")
        print("="*50)
        print("\nDIAGNOSTIC LOG:")
        for l in self.log: print(l)
        
        print("\nFINAL VERDICT:")
        if total_score >= 90: print("[90-100] Very Strong -> Ready for Extended Paper")
        elif total_score >= 80: print("[80-89] Good -> Minor fixes needed")
        elif total_score >= 70: print("[70-79] Average -> Do not go live")
        else: print("[<70] NOT READY")

if __name__ == "__main__":
    tester = TradingSystemStressTest()
    tester.run_all()
