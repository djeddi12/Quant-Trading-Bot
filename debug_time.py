import time
import requests
import hmac
import hashlib
from urllib.parse import urlencode

BASE_URL = "https://demo-fapi.binance.com"

def debug_time():
    for i in range(3):
        local_ms_1 = int(time.time() * 1000)
        r = requests.get(BASE_URL + "/fapi/v1/time")
        server_ms = r.json()["serverTime"]
        local_ms_2 = int(time.time() * 1000)
        
        offset = server_ms - ((local_ms_1 + local_ms_2) // 2)
        print(f"Iter {i}: Local1={local_ms_1}, Server={server_ms}, Local2={local_ms_2}, Offset={offset}")
        time.sleep(0.5)

if __name__ == "__main__":
    debug_time()
