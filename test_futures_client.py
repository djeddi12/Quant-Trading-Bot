from binance_futures_demo_client import sync_time, get_account, get_balance, market_order

if __name__ == "__main__":
    print("Testing binance_futures_demo_client...")
    sync_time()
    balance = get_balance("USDT")
    print(f"USDT Wallet Balance: {balance}")
    
    # Close any open positions first (optional)
    # But let's just make a small trade to verify it works
    print("Executing BUY MARKET order...")
    res = market_order("BTCUSDT", "BUY", 0.001)
    print("BUY Result:", res)
    
    print("Executing SELL MARKET order...")
    res_sell = market_order("BTCUSDT", "SELL", 0.001)
    print("SELL Result:", res_sell)
