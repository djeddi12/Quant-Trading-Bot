"""
Binance Futures Demo Mode API Client
====================================
Thin wrapper around demo-fapi.binance.com for Phase 19 USDS-M Futures paper trading.
Uses HMAC-SHA256 signing with server-time sync and recvWindow safety.
"""

import time
import hmac
import hashlib
import os
import requests
from urllib.parse import urlencode

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

API_KEY = os.environ.get("BINANCE_DEMO_API_KEY", "")
SECRET = os.environ.get("BINANCE_DEMO_SECRET", "")
BASE_URL = "https://demo-fapi.binance.com"

_time_offset = 0

def sync_time():
    global _time_offset
    t1 = int(time.time() * 1000)
    try:
        r = requests.get(BASE_URL + "/fapi/v1/time", timeout=5)
        t2 = int(time.time() * 1000)
        server_ms = r.json()["serverTime"]
        # RTT-corrected offset: align server_ms to the midpoint of our request-response loop
        _time_offset = server_ms - ((t1 + t2) // 2)
        print(f"Synced time offset: {_time_offset}ms (RTT: {t2 - t1}ms)")
    except Exception as e:
        print(f"Failed to sync server time: {e}")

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

from exchange_rules import ExchangeRules
_exchange_rules = ExchangeRules(BASE_URL, is_futures=True)

def market_order(symbol, side, target_notional, current_price):
    """Execute a USDS-M Futures MARKET order. Returns fill info + diag."""
    quantity = _exchange_rules.normalize_quantity(symbol, target_notional, current_price)
    
    local_t1 = int(time.time() * 1000)
    req_ts = _ts()
    
    params = _sign({
        "symbol": symbol,
        "side": side,
        "type": "MARKET",
        "quantity": quantity,
        "timestamp": req_ts
    })
    
    try:
        r = requests.post(BASE_URL + "/fapi/v1/order", headers=_headers(), params=params, timeout=10)
        local_t2 = int(time.time() * 1000)
        latency = local_t2 - local_t1
        
        diag = {
            "req_ts": req_ts,
            "local_t": local_t1,
            "offset": _time_offset,
            "latency": latency,
            "recv": params["recvWindow"],
            "qty": quantity
        }
        
        return {"result": r.json(), "diag": diag}
    except Exception as e:
        return {"result": {"code": -1, "msg": str(e)}, "diag": {"qty": quantity, "error": str(e)}}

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
