import unittest
from risk_agent import RiskAgent

class TestRiskAgent(unittest.TestCase):
    def setUp(self):
        self.agent = RiskAgent(base_capital=10000, max_total_exposure=1.0, max_daily_loss=0.05)

    def test_trending_full_confidence(self):
        res = self.agent.evaluate_risk("TRENDING", 1.0)
        self.assertTrue(res["approved"])
        self.assertEqual(res["exposure_fraction"], 1.0)
        self.assertEqual(res["position_size"], 10000.0)

    def test_trending_half_confidence(self):
        res = self.agent.evaluate_risk("TRENDING", 0.5)
        self.assertTrue(res["approved"])
        self.assertEqual(res["exposure_fraction"], 0.5)

    def test_breakout(self):
        res = self.agent.evaluate_risk("BREAKOUT", 1.0)
        self.assertEqual(res["exposure_fraction"], 0.8)

    def test_reversal(self):
        res = self.agent.evaluate_risk("REVERSAL", 1.0)
        self.assertEqual(res["exposure_fraction"], 0.5)

    def test_high_volatility(self):
        res = self.agent.evaluate_risk("HIGH_VOLATILITY", 1.0)
        self.assertFalse(res["approved"])
        self.assertEqual(res["exposure_fraction"], 0.0)

    def test_zero_confidence(self):
        res = self.agent.evaluate_risk("TRENDING", 0.0)
        self.assertFalse(res["approved"])
        self.assertEqual(res["exposure_fraction"], 0.0)

    def test_over_confidence_clamping(self):
        res = self.agent.evaluate_risk("TRENDING", 1.5)
        self.assertEqual(res["exposure_fraction"], 1.0)

    def test_unknown_regime(self):
        res = self.agent.evaluate_risk("UNKNOWN_REGIME", 1.0)
        self.assertFalse(res["approved"])
        self.assertEqual(res["exposure_fraction"], 0.0)

    def test_daily_loss_limit(self):
        self.agent.current_daily_loss = 0.06 # Exceeds 0.05 max
        res = self.agent.evaluate_risk("TRENDING", 1.0)
        self.assertFalse(res["approved"])
        self.assertEqual(res["reason"], "Max daily loss reached")

if __name__ == "__main__":
    unittest.main()
