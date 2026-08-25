import time
import hmac
import hashlib
import requests
from urllib.parse import urlencode

API_KEY = "lTwyyHAeKCFyG7UyAG6llWuZd09ohwBIoH4b60vEH8Ks4amHn3C2afvPhQ8PB0IZ"
SECRET = "EBR54fJ03y0lV4IFWEHzeE3LMqodtLVWsI3oiEnSEZP5odlz2JXBOgSoD3cXnZbZ"
BASE_URL = "https://demo-api.binance.com"

# Calculate time offset once at startup
_time_offset = 0

def _sync_time():
    global _time_offset
    local_ms = int(time.time() * 1000)
    r = requests.get(BASE_URL + "/api/v3/time")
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
    print("=== Account Info ===")
    params = _sign({"timestamp": _ts()})
    r = requests.get(BASE_URL + "/api/v3/account", headers=_headers(), params=params)
    print("Status:", r.status_code)
    data = r.json()
    if "balances" in data:
        print("Can Trade:", data.get("canTrade"))
        nonzero = [b for b in data["balances"] if float(b["free"]) > 0 or float(b["locked"]) > 0]
        for b in nonzero[:15]:
            print(f"  {b['asset']}: free={b['free']}, locked={b['locked']}")
    else:
        print("Response:", data)

def test_market_sell():
    """Sell back the 0.001 BTC we bought in the previous test."""
    print("\n=== Paper Market SELL: 0.001 BTC ===")
    params = _sign({
        "symbol": "BTCUSDT",
        "side": "SELL",
        "type": "MARKET",
        "quantity": 0.001,
        "timestamp": _ts()
    })
    r = requests.post(BASE_URL + "/api/v3/order", headers=_headers(), params=params)
    print("Status:", r.status_code)
    data = r.json()
    if "fills" in data:
        fill = data["fills"][0]
        print(f"SOLD {data['executedQty']} BTC @ {fill['price']}")
        print(f"Commission: {fill['commission']} {fill['commissionAsset']}")
        print(f"Status: {data['status']}")
    else:
        print("Response:", data)

def test_open_orders():
    print("\n=== Open Orders ===")
    params = _sign({"symbol": "BTCUSDT", "timestamp": _ts()})
    r = requests.get(BASE_URL + "/api/v3/openOrders", headers=_headers(), params=params)
    print("Status:", r.status_code)
    orders = r.json()
    print(f"Open orders: {len(orders) if isinstance(orders, list) else orders}")

if __name__ == "__main__":
    _sync_time()
    test_account()
    test_market_sell()
    test_open_orders()
