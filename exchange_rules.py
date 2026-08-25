import requests
import math

class ExchangeRules:
    def __init__(self, base_url, is_futures=False):
        self.base_url = base_url
        self.is_futures = is_futures
        self.symbols_info = {}
        self._load_exchange_info()

    def _load_exchange_info(self):
        try:
            endpoint = "/fapi/v1/exchangeInfo" if self.is_futures else "/api/v3/exchangeInfo"
            r = requests.get(self.base_url + endpoint, timeout=10)
            data = r.json()
            for s in data.get("symbols", []):
                sym = s["symbol"]
                filters = s.get("filters", [])
                
                step_size = 0.001
                min_qty = 0.001
                min_notional = 5.0
                
                for f in filters:
                    if f["filterType"] == "LOT_SIZE":
                        step_size = float(f["stepSize"])
                        min_qty = float(f["minQty"])
                    elif f["filterType"] == "MIN_NOTIONAL":
                        if "notional" in f:
                            min_notional = float(f["notional"])
                        elif "minNotional" in f:
                            min_notional = float(f["minNotional"])
                    # Some endpoints use NOTIONAL
                    elif f["filterType"] == "NOTIONAL":
                        if "minNotional" in f:
                            min_notional = float(f["minNotional"])
                
                self.symbols_info[sym] = {
                    "stepSize": step_size,
                    "minQty": min_qty,
                    "minNotional": min_notional
                }
            print(f"Loaded exchange rules for {len(self.symbols_info)} symbols.")
        except Exception as e:
            print(f"Failed to load exchange info: {e}")

    def normalize_quantity(self, symbol, notional_target, current_price):
        """
        Calculate valid quantity based on target notional (USDT) and exchange limits.
        """
        if symbol not in self.symbols_info:
            print(f"Warning: No exchange rules for {symbol}. Using raw division.")
            return notional_target / current_price if current_price > 0 else 0.0
            
        info = self.symbols_info[symbol]
        
        # Check against min notional
        if notional_target < info["minNotional"]:
            notional_target = info["minNotional"] * 1.05 # Add 5% buffer
            
        raw_qty = notional_target / current_price
        
        # Check min qty
        if raw_qty < info["minQty"]:
            raw_qty = info["minQty"]
            
        # Round to step size
        step = info["stepSize"]
        if step > 0:
            precision = int(round(-math.log10(step), 0))
            if precision < 0: precision = 0
            
            qty = math.floor(raw_qty / step) * step
            
            # Re-check min notional after rounding down
            if qty * current_price < info["minNotional"]:
                qty += step
                
            if precision > 0:
                qty = round(qty, precision)
            else:
                qty = int(qty)
            return qty
            
        return raw_qty
