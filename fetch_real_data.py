"""Fetch public OHLCV data from Binance (no API key required).

Downloads spot klines for the configured symbols/timeframes and writes
clean CSVs to data/<SYMBOL>_<TF>.csv with columns:
    timestamp, open, high, low, close, volume

Timestamps are UTC millis; we also add a human-readable ts_utc column.
"""

import os
import time
import csv
import math
import requests

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Prioritized assets (crypto first, then we attempt FX/index via Binance
# "synthetic"/perpetual proxies where a true spot pair exists).
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
TIMEFRAMES = ["5m", "15m", "1h"]

# Number of candles to fetch (<=1000 per request loop via start/end paging).
LIMIT_PER_REQUEST = 1000
TOTAL_CANDLES = 2000  # ~ (2000*15m) ~ 20 days on 15m; ~33h on 5m; ~83 days on 1h

BASE = "https://api.binance.com/api/v3/klines"


def fetch_klines(symbol, interval, total):
    rows = []
    # page from oldest to newest using openTime of last fetched
    end_time = None
    while len(rows) < total:
        params = {
            "symbol": symbol,
            "interval": interval,
            "limit": LIMIT_PER_REQUEST,
        }
        if end_time is not None:
            params["endTime"] = end_time
        try:
            r = requests.get(BASE, params=params, timeout=20)
            r.raise_for_status()
            batch = r.json()
        except Exception as e:
            print(f"  !! {symbol} {interval} request error: {e}")
            break
        if not batch:
            break
        # klines are ascending; to page backwards we use the first ts - 1
        rows = batch + rows
        first_ts = batch[0][0]
        end_time = first_ts - 1
        if len(batch) < LIMIT_PER_REQUEST:
            break
        # small politeness delay
        time.sleep(0.25)
    # trim to desired count, keep oldest->newest
    rows = rows[-total:]
    return rows


def write_csv(symbol, interval, rows):
    os.makedirs(OUT_DIR, exist_ok=True)
    fname = os.path.join(OUT_DIR, f"{symbol}_{interval}.csv")
    with open(fname, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "ts_utc", "open", "high", "low", "close", "volume"])
        for k in rows:
            ts = int(k[0])
            import datetime as dt
            ts_utc = dt.datetime.utcfromtimestamp(ts / 1000.0).isoformat()
            w.writerow([
                ts,
                ts_utc,
                k[1], k[2], k[3], k[4], k[5],
            ])
    print(f"  wrote {len(rows)} rows -> {fname}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Output dir: {OUT_DIR}")
    for symbol in SYMBOLS:
        for tf in TIMEFRAMES:
            print(f"Fetching {symbol} {tf} (target {TOTAL_CANDLES})...")
            try:
                rows = fetch_klines(symbol, tf, TOTAL_CANDLES)
                if rows:
                    write_csv(symbol, tf, rows)
                else:
                    print(f"  no data for {symbol} {tf}")
            except Exception as e:
                print(f"  FAILED {symbol} {tf}: {e}")


if __name__ == "__main__":
    main()
