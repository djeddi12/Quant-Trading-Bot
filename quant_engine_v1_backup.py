import numpy as np
import pandas as pd


class QuantEngine:

    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()

        required = ["open", "high", "low", "close", "volume"]

        missing = [x for x in required if x not in self.df.columns]

        if missing:
            raise ValueError(f"Missing columns: {missing}")

        if len(self.df) < 250:
            raise ValueError(
                f"Need at least 250 candles, got {len(self.df)}"
            )

    # ---------------------------------------------------------
    # INDICATORS
    # ---------------------------------------------------------

    def ema(self, period):

        return self.df["close"].ewm(
            span=period,
            adjust=False
        ).mean()

    def calculate_rsi(self, period=14):

        delta = self.df["close"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)

        rsi = 100 - (100 / (1 + rs))

        return rsi

    def calculate_atr(self, period=14):

        high = self.df["high"]
        low = self.df["low"]
        close = self.df["close"]

        previous_close = close.shift(1)

        tr = pd.concat(
            [
                high - low,
                (high - previous_close).abs(),
                (low - previous_close).abs()
            ],
            axis=1
        ).max(axis=1)

        atr = tr.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        return atr

    def calculate_adx(self, period=14):

        high = self.df["high"]
        low = self.df["low"]

        up_move = high.diff()

        down_move = -low.diff()

        plus_dm = np.where(
            (up_move > down_move) & (up_move > 0),
            up_move,
            0
        )

        minus_dm = np.where(
            (down_move > up_move) & (down_move > 0),
            down_move,
            0
        )

        atr = self.calculate_atr(period)

        plus_di = (
            100 *
            pd.Series(plus_dm, index=self.df.index)
            .ewm(alpha=1 / period, adjust=False)
            .mean()
            / atr
        )

        minus_di = (
            100 *
            pd.Series(minus_dm, index=self.df.index)
            .ewm(alpha=1 / period, adjust=False)
            .mean()
            / atr
        )

        dx = (
            100 *
            (plus_di - minus_di).abs()
            /
            (plus_di + minus_di).replace(0, np.nan)
        )

        adx = dx.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        return adx

    # ---------------------------------------------------------
    # STRUCTURE
    # ---------------------------------------------------------

    def market_structure(self, lookback=5):

        highs = self.df["high"]
        lows = self.df["low"]

        recent_high = highs.iloc[-lookback:].max()
        previous_high = highs.iloc[-lookback * 2:-lookback].max()

        recent_low = lows.iloc[-lookback:].min()
        previous_low = lows.iloc[-lookback * 2:-lookback].min()

        higher_high = recent_high > previous_high
        higher_low = recent_low > previous_low

        lower_high = recent_high < previous_high
        lower_low = recent_low < previous_low

        if higher_high and higher_low:
            return "HH-HL"

        if lower_high and lower_low:
            return "LH-LL"

        if higher_high:
            return "HH"

        if lower_low:
            return "LL"

        return "MIXED"

    # ---------------------------------------------------------
    # VOLUME
    # ---------------------------------------------------------

    def volume_ratio(self, period=20):

        current = self.df["volume"].iloc[-1]

        average = (
            self.df["volume"]
            .iloc[-period - 1:-1]
            .mean()
        )

        if average == 0:
            return 1.0

        return current / average

    # ---------------------------------------------------------
    # VOLATILITY
    # ---------------------------------------------------------

    def volatility_state(self, atr):

        atr_values = self.calculate_atr(14)

        current = atr_values.iloc[-1]

        history = atr_values.iloc[-100:]

        percentile = (
            (history < current).sum()
            / len(history)
        )

        if percentile >= 0.85:
            return "EXTREME"

        if percentile >= 0.65:
            return "HIGH"

        if percentile <= 0.25:
            return "LOW"

        return "NORMAL"

    # ---------------------------------------------------------
    # EMA ALIGNMENT
    # ---------------------------------------------------------

    def ema_alignment(self, price, ema20, ema50, ema200):

        if price > ema20 > ema50 > ema200:
            return "BULLISH"

        if price < ema20 < ema50 < ema200:
            return "BEARISH"

        return "MIXED"

    # ---------------------------------------------------------
    # TREND STRENGTH
    # ---------------------------------------------------------

    def trend_strength(self, adx):

        if adx >= 35:
            return "STRONG"

        if adx >= 25:
            return "MODERATE"

        if adx >= 18:
            return "WEAK"

        return "VERY_WEAK"

    # ---------------------------------------------------------
    # BREAKOUT
    # ---------------------------------------------------------

    def breakout_state(self, volume_ratio):

        lookback = 20

        previous_high = (
            self.df["high"]
            .iloc[-lookback - 1:-1]
            .max()
        )

        previous_low = (
            self.df["low"]
            .iloc[-lookback - 1:-1]
            .min()
        )

        price = self.df["close"].iloc[-1]

        if price > previous_high and volume_ratio >= 1.5:
            return "BULLISH_BREAKOUT"

        if price < previous_low and volume_ratio >= 1.5:
            return "BEARISH_BREAKOUT"

        return "NONE"

    # ---------------------------------------------------------
    # FEATURE VECTOR
    # ---------------------------------------------------------

    def generate_features(self):

        price = float(self.df["close"].iloc[-1])

        ema20 = float(self.ema(20).iloc[-1])
        ema50 = float(self.ema(50).iloc[-1])
        ema200 = float(self.ema(200).iloc[-1])

        rsi = float(self.calculate_rsi().iloc[-1])

        atr = float(self.calculate_atr().iloc[-1])

        adx = float(self.calculate_adx().iloc[-1])

        volume_ratio = float(self.volume_ratio())

        structure = self.market_structure()

        alignment = self.ema_alignment(
            price,
            ema20,
            ema50,
            ema200
        )

        trend = self.trend_strength(adx)

        volatility = self.volatility_state(atr)

        breakout = self.breakout_state(
            volume_ratio
        )

        return {

            "price": round(price, 8),

            "ema20": round(ema20, 8),
            "ema50": round(ema50, 8),
            "ema200": round(ema200, 8),

            "rsi14": round(rsi, 3),

            "atr14": round(atr, 8),

            "adx14": round(adx, 3),

            "volume_ratio": round(
                volume_ratio,
                3
            ),

            "structure": structure,

            "ema_alignment": alignment,

            "trend_strength": trend,

            "volatility": volatility,

            "breakout": breakout,

            "data_quality": {
                "candles": len(self.df),
                "sufficient_history": len(self.df) >= 250
            }
        }


# =============================================================
# SELF TEST
# =============================================================

def generate_test_data():

    np.random.seed(42)

    n = 300

    prices = []

    price = 100000

    for i in range(n):

        drift = 20

        noise = np.random.normal(0, 80)

        price += drift + noise

        prices.append(price)

    close = np.array(prices)

    high = close + np.random.uniform(
        20,
        100,
        n
    )

    low = close - np.random.uniform(
        20,
        100,
        n
    )

    open_price = (
        close +
        np.random.normal(0, 30, n)
    )

    volume = np.random.uniform(
        100,
        200,
        n
    )

    df = pd.DataFrame({

        "open": open_price,

        "high": high,

        "low": low,

        "close": close,

        "volume": volume

    })

    return df


if __name__ == "__main__":

    print()
    print("=" * 70)
    print("              QUANT ENGINE V1")
    print("=" * 70)

    df = generate_test_data()

    engine = QuantEngine(df)

    features = engine.generate_features()

    print()
    print("FEATURE VECTOR")
    print("-" * 70)

    import json

    print(
        json.dumps(
            features,
            indent=2
        )
    )

    print()
    print("=" * 70)
    print("QUANT ENGINE TEST COMPLETE")
    print("=" * 70)