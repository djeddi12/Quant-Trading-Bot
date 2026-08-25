from binance_futures_demo_client import sync_time, market_order, get_ticker
import time

if __name__ == "__main__":
    sync_time()
    # Test market buy on BTCUSDT
    print("Testing single order to inspect exact payload and response...")
    res = market_order("BTCUSDT", "BUY", 0.001)
    print("Result:", res)
