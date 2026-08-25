import time
import hmac
import hashlib
import requests
from urllib.parse import urlencode

import os

API_KEY = os.getenv("BINANCE_TESTNET_API_KEY", "")
SECRET = os.getenv("BINANCE_TESTNET_SECRET", "")
BASE_URL = "https://testnet.binance.vision"

def test_connection():
    # Get server time
    server_time_res = requests.get(BASE_URL + "/api/v3/time")
    server_time = server_time_res.json()["serverTime"]
    
    # Calculate offset just to be safe, but we can just use server_time directly
    timestamp = server_time
    
    endpoint = "/api/v3/account"
    params = {"timestamp": timestamp}
    query_string = urlencode(params)
    
    signature = hmac.new(
        SECRET.encode('utf-8'),
        query_string.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    
    params["signature"] = signature
    
    headers = {
        "X-MBX-APIKEY": API_KEY
    }
    
    response = requests.get(BASE_URL + endpoint, headers=headers, params=params)
    print("Status:", response.status_code)
    try:
        data = response.json()
        print("Can Trade:", data.get("canTrade"))
        # Print balances > 0
        if "balances" in data:
            balances = [b for b in data["balances"] if float(b["free"]) > 0 or float(b["locked"]) > 0]
            print("Balances:", balances)
    except Exception as e:
        print("Error parsing response:", e)

if __name__ == "__main__":
    test_connection()
