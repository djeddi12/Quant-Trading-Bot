import asyncio
import json
import sqlite3
import datetime as dt
import time
from collections import defaultdict

import pandas as pd
import websockets

# Import frozen modules from previous phases
from quant_engine import QuantEngine
from pipeline_v31_sweep import SmartStabilizer, MIN_HISTORY
import pipeline_realdata_test as R

# Import functional agents
from risk_agent import RiskAgent
from execution_agent import ExecutionAgent

# Config
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
TIMEFRAMES = ["5m", "15m", "1h"]
DB_NAME = "futures_trade_journal.sqlite"

# Frozen Adaptive parameters (from Phase 18)
ADAPTIVE_POLICY = "adaptive"
ADAPTIVE_PARAMS = {"confirmation": 4, "margin": 10, "min_duration": 5}

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS signal_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            symbol TEXT,
            timeframe TEXT,
            raw_v30_regime TEXT,
            adaptive_regime TEXT,
            confidence REAL,
            signal TEXT,
            risk_approved INTEGER,
            execution_approved INTEGER,
            reject_reason TEXT,
            position_size REAL,
            price_at_signal REAL,
            bid REAL,
            ask REAL,
            spread_bps REAL,
            expected_cost_bps REAL,
            simulated_fill REAL,
            position INTEGER,
            exit_price REAL,
            gross_pnl REAL,
            fees REAL,
            net_pnl REAL
        )
    ''')
    conn.commit()
    return conn

class PaperEngine:
    def __init__(self, symbol, timeframe, db_conn):
        self.symbol = symbol
        self.timeframe = timeframe
        self.db = db_conn
        
        # Frozen stabilizer
        self.stabilizer = SmartStabilizer(policy=ADAPTIVE_POLICY, params=ADAPTIVE_PARAMS)
        
        # Functional Agents
        self.risk_agent = RiskAgent(base_capital=10000.0, max_total_exposure=1.0, max_daily_loss=0.05)
        self.execution_agent = ExecutionAgent(max_spread_bps=15.0, base_cost_multiplier_limit=2.0)
        
        # OHLCV buffer initialized with historical candles for warm-up
        self.df_buffer = self._warmup_buffer()
        
        # Current market state (updated via bookTicker stream)
        self.current_bid = 0.0
        self.current_ask = 0.0
        
        # Position state
        self.position = 0
        self.entry_price = 0.0
        
    def _warmup_buffer(self):
        """Warm up the candle buffer with historical candles from Futures Demo REST API."""
        import requests
        limit = MIN_HISTORY + 50
        url = "https://demo-fapi.binance.com/fapi/v1/klines"
        try:
            r = requests.get(url, params={
                "symbol": self.symbol,
                "interval": self.timeframe,
                "limit": limit
            }, timeout=10)
            data = r.json()
            rows = []
            for item in data:
                rows.append({
                    "timestamp": pd.to_datetime(item[0], unit='ms'),
                    "open": float(item[1]),
                    "high": float(item[2]),
                    "low": float(item[3]),
                    "close": float(item[4]),
                    "volume": float(item[5])
                })
            df_warm = pd.DataFrame(rows)
            print(f"[{self.symbol} {self.timeframe}] Warm-up successful. Buffer size: {len(df_warm)}")
            return df_warm
        except Exception as e:
            print(f"[{self.symbol} {self.timeframe}] Warm-up failed: {e}. Starting with empty buffer.")
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
        
    def update_book(self, bid, ask):
        self.current_bid = bid
        self.current_ask = ask

    def process_kline(self, kline_data):
        """Called when a candle closes."""
        row = {
            "timestamp": pd.to_datetime(kline_data['t'], unit='ms'),
            "open": float(kline_data['o']),
            "high": float(kline_data['h']),
            "low": float(kline_data['l']),
            "close": float(kline_data['c']),
            "volume": float(kline_data['v'])
        }
        self.df_buffer = pd.concat([self.df_buffer, pd.DataFrame([row])], ignore_index=True)
        
        if len(self.df_buffer) > MIN_HISTORY + 50:
            self.df_buffer = self.df_buffer.iloc[-MIN_HISTORY - 50:].reset_index(drop=True)
            
        if len(self.df_buffer) >= MIN_HISTORY:
            self._evaluate_signal(row['timestamp'], row['close'])

    def _evaluate_signal(self, timestamp, close_price):
        # 1. Run Frozen V3.0
        try:
            engine = QuantEngine(self.df_buffer)
            f = engine.generate_features()
            raw_regime = f["regime"]
            raw_scores = f.get("regime_scores", {})
            confidence = f.get("confidence", 1.0)
        except Exception:
            return

        # 2. Update Frozen Adaptive V3.1
        self.stabilizer.update(raw_regime, raw_scores)
        adaptive_regime = self.stabilizer.current
        
        # 3. Determine Initial Target Position
        target_pos = 1 if adaptive_regime == "TRENDING" else 0
        signal = None
        if target_pos != self.position:
            signal = "ENTER_LONG" if target_pos == 1 else "EXIT_LONG"
            
        if signal:
            self._process_trade_workflow(timestamp, raw_regime, adaptive_regime, confidence, signal, close_price)

    def _process_trade_workflow(self, timestamp, raw_regime, adaptive_regime, confidence, signal, close_price):
        bid = self.current_bid
        ask = self.current_ask
        
        if bid <= 0 or ask <= 0:
            bid = close_price * 0.9999
            ask = close_price * 1.0001
            
        # --- RISK AGENT ---
        risk_res = self.risk_agent.evaluate_risk(adaptive_regime, confidence)
        if not risk_res["approved"] and signal == "ENTER_LONG":
            self._log_journal(timestamp, raw_regime, adaptive_regime, confidence, signal, False, False, risk_res["reason"], 0.0, close_price, bid, ask, 0.0, 0.0, 0.0)
            return

        # --- EXECUTION AGENT ---
        exec_approved, exec_reason, expected_cost_bps = self.execution_agent.evaluate_execution(signal, close_price, bid, ask)
        if not exec_approved:
            self._log_journal(timestamp, raw_regime, adaptive_regime, confidence, signal, True, False, exec_reason, risk_res["position_size"], close_price, bid, ask, expected_cost_bps, 0.0, 0.0)
            return
            
        # --- PAPER FILL (simulated) ---
        spread_bps = ((ask - bid) / bid) * 10000
        simulated_fill = ask if signal == "ENTER_LONG" else bid
        
        # --- DEMO FUTURES API EXECUTION (actual demo fill) ---
        demo_fill_price = 0.0
        demo_status = "SKIPPED"
        diag_str = ""
        try:
            from binance_futures_demo_client import sync_time, market_order, get_order
            sync_time()
            
            target_notional = 100.0 # $100 nominal trade size for demo
            
            resp = market_order(self.symbol, "BUY" if signal == "ENTER_LONG" else "SELL", target_notional, close_price)
            result = resp["result"]
            diag = resp["diag"]
            
            diag_str = f"|diag={json.dumps(diag)}"
            
            if "orderId" in result:
                order_id = result["orderId"]
                demo_status = result.get("status", "NEW")
                
                # Sleep a short moment to allow the testnet matcher to fill the order
                time.sleep(0.5)
                fill_query = get_order(self.symbol, order_id)
                if "avgPrice" in fill_query:
                    demo_fill_price = float(fill_query["avgPrice"])
                    demo_status = fill_query.get("status", "FILLED")
            elif "code" in result:
                demo_status = f"ERR:{result['code']}"
        except Exception as e:
            demo_status = f"EXCEPTION:{e}"
        
        fees = simulated_fill * (10.0 / 10000)
        gross_pnl, net_pnl, exit_price = 0.0, 0.0, 0.0
        
        if signal == "EXIT_LONG":
            exit_price = simulated_fill
            gross_pnl = (exit_price / self.entry_price) - 1.0
            net_pnl = gross_pnl - (fees / exit_price) - (self.entry_price * (10.0/10000) / self.entry_price)
            self.position = 0
            self.entry_price = 0.0
        elif signal == "ENTER_LONG":
            self.position = 1
            self.entry_price = simulated_fill

        # Compare simulated vs actual demo fill
        slippage_vs_demo = 0.0
        if demo_fill_price > 0 and simulated_fill > 0:
            slippage_vs_demo = abs(demo_fill_price - simulated_fill) / simulated_fill * 10000

        self._log_journal(timestamp, raw_regime, adaptive_regime, confidence, signal, True, True, f"Executed|demo={demo_status}|demo_px={demo_fill_price:.2f}|slip={slippage_vs_demo:.1f}bps{diag_str}", risk_res["position_size"], close_price, bid, ask, expected_cost_bps, simulated_fill, spread_bps)
        print(f"[{timestamp}] {self.symbol} {self.timeframe} | {signal} | V3.1: {adaptive_regime} | Spread: {spread_bps:.1f}bps | Demo: {demo_status} @ {demo_fill_price:.2f} vs Sim: {simulated_fill:.2f} | d={slippage_vs_demo:.1f}bps")

    def _log_journal(self, ts, raw_r, adp_r, conf, sig, r_appr, e_appr, reason, pos_size, px, bid, ask, exp_cost, sim_fill, spread):
        cursor = self.db.cursor()
        cursor.execute('''
            INSERT INTO signal_journal (
                timestamp, symbol, timeframe, raw_v30_regime, adaptive_regime, 
                confidence, signal, risk_approved, execution_approved, reject_reason,
                position_size, price_at_signal, bid, ask, spread_bps, expected_cost_bps,
                simulated_fill, position, exit_price, gross_pnl, fees, net_pnl
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, 0.0)
        ''', (
            str(ts), self.symbol, self.timeframe, raw_r, adp_r, conf, sig, 
            int(r_appr), int(e_appr), reason, pos_size, px, bid, ask, spread, 
            exp_cost, sim_fill, self.position, 0.0
        ))
        self.db.commit()

async def binance_ws_loop():
    conn = init_db()
    engines = {}
    
    for sym in SYMBOLS:
        for tf in TIMEFRAMES:
            engines[f"{sym.lower()}@kline_{tf}"] = PaperEngine(sym, tf, conn)
            
    # Combine klines and bookTickers for USDS-M Futures Demo
    streams = [f"{sym.lower()}@kline_{tf}" for sym in SYMBOLS for tf in TIMEFRAMES]
    streams += [f"{sym.lower()}@bookTicker" for sym in SYMBOLS]
    url = f"wss://demo-fstream.binance.com/stream?streams={'/'.join(streams)}"
    
    while True:
        try:
            print(f"Connecting to Binance Futures Demo WebSocket ({len(streams)} streams)...")
            async with websockets.connect(url, ping_interval=20, ping_timeout=10, open_timeout=30) as ws:
                print("Connected to Futures Demo WS!")
                while True:
                    msg = await ws.recv()
                    wrapper = json.loads(msg)
                    data = wrapper.get("data", wrapper)
                    
                    # Book Ticker Update
                    if 'u' in data and 'b' in data and 'a' in data: 
                        sym = data['s']
                        bid = float(data['b'])
                        ask = float(data['a'])
                        for tf in TIMEFRAMES:
                            key = f"{sym.lower()}@kline_{tf}"
                            if key in engines:
                                engines[key].update_book(bid, ask)
                            
                    # Kline Update
                    elif 'e' in data and data['e'] == 'kline':
                        kline = data['k']
                        if kline['x']:  # candle closed
                            stream_key = f"{data['s'].lower()}@kline_{kline['i']}"
                            if stream_key in engines:
                                engines[stream_key].process_kline(kline)
                            
        except Exception as e:
            print(f"WebSocket Error: {e}. Reconnecting in 5s...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    print("Phase 19: Frozen Adaptive Futures Forward/Paper Test — Live Orderbook")
    print("Symbols:", SYMBOLS)
    print("Timeframes:", TIMEFRAMES)
    print("Mode: USDS-M Futures Demo API")
    print("Risk: max_daily_loss=5%, max_exposure=100%")
    print("Execution: max_spread=15bps, cost_limit=2.0x base")
    print("All parameters FROZEN. No optimization during run.")
    print("-" * 60)
    asyncio.run(binance_ws_loop())
