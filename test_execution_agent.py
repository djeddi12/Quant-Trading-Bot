import unittest
from execution_agent import ExecutionAgent

class TestExecutionAgent(unittest.TestCase):
    def setUp(self):
        # Base assumed cost is 15 bps, max spread 15 bps, max multiplier 2.0x (30 bps total)
        self.agent = ExecutionAgent(max_spread_bps=15.0, base_cost_multiplier_limit=2.0)

    def test_normal_spread_accept(self):
        # Spread is 10 bps. Slippage = 5 bps, Fee = 10 bps -> Total = 15 bps (1.0x cost)
        price = 1000.0
        bid = 999.5  
        ask = 1000.5
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", price, bid, ask)
        self.assertTrue(approved)

    def test_high_spread_reject(self):
        # Spread is 20 bps (exceeds max_spread_bps of 15.0)
        price = 1000.0
        bid = 999.0  
        ask = 1001.0
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", price, bid, ask)
        self.assertFalse(approved)
        self.assertIn("Spread too high", reason)

    def test_cost_multiplier_reject(self):
        self.agent.max_spread_bps = 100.0
        # Spread = 44 bps -> Slippage = 22, Fees = 10 -> Total = 32 bps. Multiplier = 2.13x (Fail)
        price = 1000.0
        bid = 997.8
        ask = 1002.2
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", price, bid, ask)
        self.assertFalse(approved)
        self.assertIn("Cost multiplier", reason)

    def test_cost_greater_than_breakeven_reject(self):
        self.agent.max_spread_bps = 100.0
        # Spread = 50 bps -> slippage 25 + fee 10 = 35 bps. Multiplier = 2.33x. 
        # Since limit is 2.0x, it should REJECT.
        price = 1000.0
        bid = 997.5
        ask = 1002.5
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", price, bid, ask)
        self.assertFalse(approved)
        self.assertIn("exceeds limit", reason)

    def test_missing_bid_ask(self):
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", 1000.0, 0.0, 1000.0)
        self.assertFalse(approved)
        self.assertIn("Invalid Orderbook", reason)

    def test_negative_price(self):
        approved, reason, cost = self.agent.evaluate_execution("ENTER_LONG", 1000.0, -100.0, 1000.0)
        self.assertFalse(approved)
        self.assertIn("Invalid Orderbook", reason)

if __name__ == "__main__":
    unittest.main()
