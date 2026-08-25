import sqlite3
import pandas as pd

for name, db in [("Spot", "paper_trade_journal.sqlite"), ("Futures", "futures_trade_journal.sqlite")]:
    conn = sqlite3.connect(db)
    df = pd.read_sql_query("SELECT * FROM signal_journal", conn)
    conn.close()
    
    executed = df[df["execution_approved"] == 1]
    entries = executed[executed["signal"] == "ENTER_LONG"]
    exits = executed[executed["signal"] == "EXIT_LONG"]
    
    print(f"=== {name} ===")
    print(f"  Total signals logged: {len(df)}")
    print(f"  Executed trades: {len(executed)}")
    print(f"  ENTER_LONG: {len(entries)}")
    print(f"  EXIT_LONG (closed): {len(exits)}")
    
    if len(executed) > 0:
        print("  Details:")
        for _, r in executed.iterrows():
            ts = r.get("timestamp", "")
            sym = r.get("symbol", "")
            tf = r.get("timeframe", "")
            sig = r.get("signal", "")
            regime = r.get("adaptive_regime", "")
            fill = r.get("simulated_fill", 0)
            reason = str(r.get("reject_reason", ""))[:100]
            print(f"    [{ts}] {sym} {tf} | {sig} | {regime} | fill={fill} | {reason}")
    print()
