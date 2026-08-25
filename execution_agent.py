class ExecutionAgent:
    """
    Evaluates whether a trade signal makes economic sense to execute based on 
    current market liquidity, spread, and phase 18 break-even metrics.
    """
    def __init__(self, max_spread_bps=15.0, base_cost_multiplier_limit=2.0):
        # We know V3.1 Adaptive breaks even around 2.37x base costs.
        # So we reject execution if cost exceeds 2.0x as a safety buffer.
        self.max_spread_bps = max_spread_bps
        self.base_cost_multiplier_limit = base_cost_multiplier_limit
        
        # Base assumptions from Phase 18
        self.assumed_base_cost_bps = 15.0 # (0.1% fee + 0.05% slippage = 0.15% = 15 bps)

    def evaluate_execution(self, signal, price, bid, ask):
        """
        Returns (approved: bool, reason: str, expected_cost_bps: float)
        """
        if signal not in ("ENTER_LONG", "EXIT_LONG"):
            return False, "No Signal", 0.0

        if bid <= 0 or ask <= 0:
            return False, "Invalid Orderbook (Bid/Ask <= 0)", 0.0

        spread_bps = ((ask - bid) / bid) * 10000

        # Slippage proxy: half the spread plus exchange fees (10 bps)
        slippage_bps = spread_bps / 2.0 
        fees_bps = 10.0
        expected_cost_bps = slippage_bps + fees_bps

        cost_multiplier = expected_cost_bps / self.assumed_base_cost_bps

        if spread_bps > self.max_spread_bps:
            return False, f"Spread too high: {spread_bps:.1f} bps", expected_cost_bps

        if cost_multiplier > self.base_cost_multiplier_limit:
            return False, f"Cost multiplier {cost_multiplier:.2f}x exceeds limit", expected_cost_bps

        return True, "Execution Approved", expected_cost_bps
