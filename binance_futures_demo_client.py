"""
Binance Futures Demo Mode API Client
====================================
Thin wrapper around demo-fapi.binance.com for Phase 19 USDS-M Futures paper trading.
Uses HMAC-SHA256 signing with server-time sync and recvWindow safety.
"""

import time
import hmac
import hashlib
import requests
from urllib.parse import urlencode

API_KEY = "lTwyyHAeKCFyG7UyAG6llWuZd09ohwBIoH4b60vEH8Ks4amHn3C2afvPhQ8PB0IZ"
SECRET = "EBR54fJ03y0lV4IFWEHzeE3LMqodtLVWsI3oiEnSEZP5odlz2JXBOgSoD3cXnZbZ"
BASE_URL = "https://demo-fapi.binance.com"

_time_offset = 0

def sync_time():
    global _time_offset
    local_ms = int(time.time() * 1000)
    try:
        r = requests.get(BASE_URL + "/fapi/v1/time", timeout=5)
        server_ms = r.json()["serverTime"]
        _time_offset = server_ms - local_ms
        print(f"Synced time offset: {_time_offset}ms")
    except Exception as e:
        print(f"Failed to sync server time: {e}")
        _time_offset = 0

def _ts():
    return int(time.time() * 1000) + _time_offset - 3000

def _sign(params):
    params["recvWindow"] = 60000
    query = urlencode(params)
    sig = hmac.new(SECRET.encode(), query.encode(), hashlib.sha256).hexdigest()
    params["signature"] = sig
    return params

def _headers():
    return {"X-MBX-APIKEY": API_KEY}

def get_account():
    params = _sign({"timestamp": _ts()})
    r = requests.get(BASE_URL + "/fapi/v2/account", headers=_headers(), params=params, timeout=10)
    return r.json()

def get_ticker(symbol):
    r = requests.get(BASE_URL + "/fapi/v1/ticker/bookTicker", params={"symbol": symbol}, timeout=5)
    return r.json()

def market_order(symbol, side, quantity):
    """Execute a USDS-M Futures MARKET order. Returns fill info or error."""
    params = _sign({
        "symbol": symbol,
        "side": side,
        "type": "MARKET",
        "quantity": quantity,
        "timestamp": _ts()
    })
    r = requests.post(BASE_URL + "/fapi/v1/order", headers=_headers(), params=params, timeout=10)
    return r.json()

def get_order(symbol, order_id):
    """Query order details to check fill price and execution status."""
    params = _sign({
        "symbol": symbol,
        "orderId": order_id,
        "timestamp": _ts()
    })
    r = requests.get(BASE_URL + "/fapi/v1/order", headers=_headers(), params=params, timeout=10)
    return r.json()

def get_open_orders(symbol):
    params = _sign({"symbol": symbol, "timestamp": _ts()})
    r = requests.get(BASE_URL + "/fapi/v1/openOrders", headers=_headers(), params=params, timeout=10)
    return r.json()

def get_balance(asset="USDT"):
    """Get wallet balance for a specific asset (default USDT)."""
    acc = get_account()
    if "assets" in acc:
        for a in acc["assets"]:
            if a["asset"] == asset:
                return float(a["walletBalance"])
    return 0.0
