import time
import hmac
import hashlib
import requests
from urllib.parse import urlencode

API_KEY = "lTwyyHAeKCFyG7UyAG6llWuZd09ohwBIoH4b60vEH8Ks4amHn3C2afvPhQ8PB0IZ"
SECRET = "EBR54fJ03y0lV4IFWEHzeE3LMqodtLVWsI3oiEnSEZP5odlz2JXBOgSoD3cXnZbZ"
BASE_URL = "https://demo-fapi.binance.com"

# Calculate time offset once at startup
_time_offset = 0

def _sync_time():
    global _time_offset
    local_ms = int(time.time() * 1000)
    r = requests.get(BASE_URL + "/fapi/v1/time")
    server_ms = r.json()["serverTime"]
    _time_offset = server_ms - local_ms
    print(f"Time offset: {_time_offset}ms")

def _ts():
    return int(time.time() * 1000) + _time_offset

def _sign(params):
    query = urlencode(params)
    sig = hmac.new(SECRET.encode(), query.encode(), hashlib.sha256).hexdigest()
    params["signature"] = sig
    return params

def _headers():
    return {"X-MBX-APIKEY": API_KEY}

def test_account():
    print("=== Futures Account Info ===")
    params = _sign({"timestamp": _ts()})
    r = requests.get(BASE_URL + "/fapi/v2/account", headers=_headers(), params=params)
    print("Status:", r.status_code)
    data = r.json()
    if "assets" in data:
        nonzero = [b for b in data["assets"] if float(b["walletBalance"]) > 0]
        print("Balances with value:")
        for b in nonzero[:15]:
            print(f"  {b['asset']}: walletBalance={b['walletBalance']}, marginBalance={b['marginBalance']}")
    else:
        print("Response:", data)

def test_market_buy():
    print("\n=== Futures Market Buy: 0.001 BTC ===")
    params = _sign({
        "symbol": "BTCUSDT",
        "side": "BUY",
        "type": "MARKET",
        "quantity": 0.001,
        "timestamp": _ts()
    })
    r = requests.post(BASE_URL + "/fapi/v1/order", headers=_headers(), params=params)
    print("Status:", r.status_code)
    data = r.json()
    print("Response:", data)

def test_position():
    print("\n=== Active Positions ===")
    params = _sign({"timestamp": _ts()})
    r = requests.get(BASE_URL + "/fapi/v2/positionRisk", headers=_headers(), params=params)
    print("Status:", r.status_code)
    positions = r.json()
    if isinstance(positions, list):
        active = [p for p in positions if float(p["positionAmt"]) != 0]
        print("Active positions:")
        for p in active:
            print(f"  {p['symbol']}: amt={p['positionAmt']}, entry={p['entryPrice']}, pnl={p['unRealizedProfit']}")
    else:
        print("Response:", positions)

if __name__ == "__main__":
    _sync_time()
    test_account()
    test_market_buy()
    test_position()
