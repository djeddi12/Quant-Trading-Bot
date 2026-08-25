import math

class RiskAgent:
    """
    Determines position sizing, max exposure, and daily loss limits based on 
    the current regime, volatility, and confidence levels.
    """
    def __init__(self, base_capital=10000.0, max_total_exposure=1.0, max_daily_loss=0.05):
        self.base_capital = base_capital
        self.max_total_exposure = max_total_exposure
        self.max_daily_loss = max_daily_loss
        
        # State tracking for daily loss limit
        self.current_daily_loss = 0.0
        
        # Regime-specific exposure sizing
        self.regime_exposure = {
            "TRENDING": 1.0,
            "BREAKOUT": 0.8,
            "REVERSAL": 0.5,
            "RANGING": 0.0,
            "HIGH_VOLATILITY": 0.0
        }

    def evaluate_risk(self, regime, confidence, current_capital=None):
        """
        Returns a dictionary containing position_size, exposure_fraction, and approved boolean.
        """
        if self.current_daily_loss >= self.max_daily_loss:
            return {"position_size": 0.0, "exposure_fraction": 0.0, "approved": False, "reason": "Max daily loss reached"}
            
        cap = current_capital if current_capital else self.base_capital
        
        # Clamp confidence
        confidence = max(0.0, min(1.0, float(confidence)))
        
        # Determine base exposure
        exposure_multiplier = self.regime_exposure.get(regime, 0.0)
        
        adjusted_exposure = exposure_multiplier * confidence
        adjusted_exposure = min(adjusted_exposure, self.max_total_exposure)
        
        position_size = cap * adjusted_exposure
        
        if position_size <= 0:
            return {"position_size": 0.0, "exposure_fraction": 0.0, "approved": False, "reason": f"Zero exposure for {regime} or zero conf"}
            
        return {
            "position_size": position_size,
            "exposure_fraction": adjusted_exposure,
            "approved": True,
            "reason": "Risk limits passed"
        }
