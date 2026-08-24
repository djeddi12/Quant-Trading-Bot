import json
import math
import random
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

from quant_engine import QuantEngine


# ============================================================
# CONFIG
# ============================================================

SEEDS = [11, 22, 33, 44, 55]

N_CANDLES = 320

REGIMES = [
    "BULL_TREND",
    "BEAR_TREND",
    "RANGE",
    "BULL_BREAKOUT",
    "BEAR_BREAKOUT",
    "REVERSAL",
]

EXPECTED = {
    "BULL_TREND": "TRENDING",
    "BEAR_TREND": "TRENDING",
    "RANGE": "RANGING",
    "BULL_BREAKOUT": "BREAKOUT",
    "BEAR_BREAKOUT": "BREAKOUT",
    "REVERSAL": "REVERSAL",
}


# ============================================================
# OPTIONAL QWEN AGENT
# ============================================================

try:
    from qwen_regime_agent import QwenRegimeAgent
except ImportError:
    QwenRegimeAgent = None


# ============================================================
# RESULT
# ============================================================

@dataclass
class CaseResult:
    name: str
    seed: int
    expected: str
    quant: str
    qwen: str | None
    quant_pass: bool
    qwen_pass: bool | None
    latency: float


# ============================================================
# RNG
# ============================================================

def rng_for(seed: int):
    return np.random.default_rng(seed)


# ============================================================
# OHLCV NORMALIZATION
# ============================================================

def normalize_ohlcv(df):

    df = df.copy()

    numeric = [
        "open",
        "high",
        "low",
        "close",
        "volume",
    ]

    for col in numeric:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df["high"] = np.maximum(
        df["high"],
        np.maximum(
            df["open"],
            df["close"]
        )
    )

    df["low"] = np.minimum(
        df["low"],
        np.minimum(
            df["open"],
            df["close"]
        )
    )

    df["volume"] = df["volume"].clip(
        lower=1
    )

    return df.reset_index(drop=True)


# ============================================================
# GENERIC OHLC BUILDER
# ============================================================

def build_ohlcv(
    closes,
    volume,
    wick_factor=0.25,
    min_wick=0.02,
):

    closes = np.asarray(
        closes,
        dtype=float
    )

    volume = np.asarray(
        volume,
        dtype=float
    )

    n = len(closes)

    opens = np.empty(n)

    opens[0] = closes[0]

    opens[1:] = closes[:-1]

    body = np.abs(
        closes - opens
    )

    wick = (
        body * wick_factor
        + min_wick
    )

    highs = (
        np.maximum(
            opens,
            closes
        )
        + wick
    )

    lows = (
        np.minimum(
            opens,
            closes
        )
        - wick
    )

    return normalize_ohlcv(
        pd.DataFrame({
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "volume": volume,
        })
    )


# ============================================================
# 1. BULL TREND
#
# Important:
# Do NOT make the final candle a fresh breakout.
#
# We want:
#
# EMA       = BULLISH
# Structure = HH-HL
# ADX       = STRONG
# Breakout  = NONE
# ============================================================

def generate_bull_trend(
    seed,
    n=N_CANDLES
):

    rng = rng_for(seed)

    closes = np.zeros(n)

    price = 100.0

    # Strong directional trend.
    for i in range(n):

        noise = rng.normal(
            0,
            0.045
        )

        drift = 0.115

        price *= (
            1
            + (drift + noise) / 100
        )

        closes[i] = price

    # --------------------------------------------------------
    # Prevent the latest candle from becoming a breakout.
    #
    # Keep bullish structure but flatten the last section.
    # --------------------------------------------------------

    anchor = closes[-26]

    for j in range(26):

        progress = j / 25

        closes[-26 + j] = (
            anchor
            + 0.65 * progress
            + rng.normal(0, 0.025)
        )

    # Create clear HH-HL structure inside last 20 candles.
    base = closes[-20:].copy()

    for j in range(20):

        wave = (
            0.18
            * math.sin(j / 2.0)
        )

        trend = (
            j * 0.018
        )

        base[j] = (
            base[j]
            + wave
            + trend
        )

    closes[-20:] = base

    # Ensure current close is below previous resistance.
    previous_resistance = np.max(
        closes[-21:-1]
    )

    if closes[-1] >= previous_resistance:

        closes[-1] = (
            previous_resistance
            - 0.08
        )

    volume = rng.uniform(
        900,
        1100,
        n
    )

    return build_ohlcv(
        closes,
        volume,
        wick_factor=0.25,
        min_wick=0.025
    )


# ============================================================
# 2. BEAR TREND
# ============================================================

def generate_bear_trend(
    seed,
    n=N_CANDLES
):

    rng = rng_for(seed)

    closes = np.zeros(n)

    price = 100.0

    for i in range(n):

        noise = rng.normal(
            0,
            0.045
        )

        drift = -0.115

        price *= (
            1
            + (drift + noise) / 100
        )

        closes[i] = price

    # Flatten final section to avoid false breakout.
    anchor = closes[-26]

    for j in range(26):

        progress = j / 25

        closes[-26 + j] = (
            anchor
            - 0.65 * progress
            + rng.normal(0, 0.025)
        )

    base = closes[-20:].copy()

    for j in range(20):

        wave = (
            0.18
            * math.sin(j / 2.0)
        )

        trend = (
            -j * 0.018
        )

        base[j] = (
            base[j]
            + wave
            + trend
        )

    closes[-20:] = base

    previous_support = np.min(
        closes[-21:-1]
    )

    if closes[-1] <= previous_support:

        closes[-1] = (
            previous_support
            + 0.08
        )

    volume = rng.uniform(
        900,
        1100,
        n
    )

    return build_ohlcv(
        closes,
        volume,
        wick_factor=0.25,
        min_wick=0.025
    )


# ============================================================
# 3. RANGE
#
# Goal:
# MIXED EMA
# MIXED structure
# WEAK ADX
# no breakout
# ============================================================

def generate_range(
    seed,
    n=N_CANDLES
):

    rng = rng_for(seed)

    closes = np.zeros(n)

    center = 100.0

    # A GENUINE range is achieved by a FAST, mean-reverting
    # oscillation: a short period (3-4 candles) with modest amplitude
    # plus enough noise that directional moves cancel out within the
    # ADX / structure windows. This keeps EMA alignment MIXED and the
    # market bound -- unlike a slow sine, which locally looks like a
    # trend and produces a falsely-high ADX.
    for i in range(n):

        cycle = (
            0.80
            * math.sin(i / 3.5)
        )

        noise = rng.normal(
            0,
            0.16
        )

        closes[i] = (
            center
            + cycle
            + noise
        )

    # Keep final price safely inside the range band.
    closes[-1] = (
        center
        + rng.normal(0, 0.15)
    )

    volume = rng.uniform(
        700,
        950,
        n
    )

    return build_ohlcv(
        closes,
        volume,
        wick_factor=0.45,
        min_wick=0.04
    )


# ============================================================
# 4 / 5. BREAKOUT
#
# Pre-breakout range followed by a strong final displacement.
# ============================================================

def generate_breakout(
    seed,
    direction="BULL",
    n=N_CANDLES
):

    rng = rng_for(seed)

    pre = n - 8

    closes = []

    # --------------------------------------------------------
    # Stable range
    # --------------------------------------------------------

    for i in range(pre):

        cycle = (
            0.65
            * math.sin(i / 6.0)
        )

        noise = rng.normal(
            0,
            0.045
        )

        closes.append(
            100
            + cycle
            + noise
        )

    resistance = max(
        closes[-20:]
    )

    support = min(
        closes[-20:]
    )

    # --------------------------------------------------------
    # Breakout phase
    # --------------------------------------------------------

    if direction == "BULL":

        level = resistance

        for j in range(8):

            level += (
                0.35
                + rng.uniform(
                    0.08,
                    0.18
                )
            )

            closes.append(level)

    else:

        level = support

        for j in range(8):

            level -= (
                0.35
                + rng.uniform(
                    0.08,
                    0.18
                )
            )

            closes.append(level)

    closes = np.asarray(
        closes[:n],
        dtype=float
    )

    volume = rng.uniform(
        850,
        1050,
        n
    )

    # Strong volume expansion.
    volume[-1] = 2200
    volume[-2] = 1900
    volume[-3] = 1650

    df = build_ohlcv(
        closes,
        volume,
        wick_factor=0.22,
        min_wick=0.03
    )

    return df


# ============================================================
# 6. REVERSAL
#
# We explicitly construct:
#
# OLD TREND
#     ↓
# TRANSITION
#     ↓
# NEW TREND
#
# The last 20 candles must represent the new structure.
# The historical reference must represent the old structure.
# ============================================================

def generate_reversal(
    seed,
    direction="BULL",
    n=N_CANDLES
):

    rng = rng_for(seed)

    closes = []

    price = 120.0

    # Proportions are chosen so the DIRECTION FLIP lands RECENTLY
    # (roughly 40-60 candles before the final bar). A reversal must be
    # a fresh transition, not an already-established new trend: the
    # engine's fast-EMA alignment only turns around ~20-40 candles
    # after the price actually changes direction, so keeping the new
    # trend SHORT leaves the flip within the detection window.
    old_len = 250
    transition_len = 30
    new_len = n - old_len - transition_len

    # --------------------------------------------------------
    # OLD TREND
    # --------------------------------------------------------

    if direction == "BULL":

        old_drift = -0.13

    else:

        old_drift = 0.13

    for i in range(old_len):

        noise = rng.normal(
            0,
            0.035
        )

        price *= (
            1
            + (old_drift + noise)
            / 100
        )

        closes.append(price)

    # --------------------------------------------------------
    # TRANSITION
    # --------------------------------------------------------

    if direction == "BULL":

        transition_drifts = np.linspace(
            -0.08,
            0.16,
            transition_len
        )

    else:

        transition_drifts = np.linspace(
            0.08,
            -0.16,
            transition_len
        )

    for drift in transition_drifts:

        noise = rng.normal(
            0,
            0.025
        )

        price *= (
            1
            + (drift + noise)
            / 100
        )

        closes.append(price)

    # --------------------------------------------------------
    # NEW TREND
    # --------------------------------------------------------

    if direction == "BULL":

        new_drift = 0.16

    else:

        new_drift = -0.16

    for i in range(new_len):

        noise = rng.normal(
            0,
            0.025
        )

        price *= (
            1
            + (new_drift + noise)
            / 100
        )

        closes.append(price)

    closes = np.asarray(
        closes[:n],
        dtype=float
    )

    # --------------------------------------------------------
    # Important:
    # prevent final candle from becoming breakout.
    # --------------------------------------------------------

    if direction == "BULL":

        resistance = np.max(
            closes[-21:-1]
        )

        if closes[-1] >= resistance:

            closes[-1] = (
                resistance
                - 0.05
            )

    else:

        support = np.min(
            closes[-21:-1]
        )

        if closes[-1] <= support:

            closes[-1] = (
                support
                + 0.05
            )

    volume = rng.uniform(
        900,
        1100,
        n
    )

    # Transition volume.
    volume[
        old_len:
        old_len + transition_len
    ] *= 1.30

    return build_ohlcv(
        closes,
        volume,
        wick_factor=0.25,
        min_wick=0.025
    )


# ============================================================
# DATASET FACTORY
# ============================================================

def generate_case(
    regime,
    seed
):

    if regime == "BULL_TREND":

        return generate_bull_trend(
            seed
        )

    if regime == "BEAR_TREND":

        return generate_bear_trend(
            seed
        )

    if regime == "RANGE":

        return generate_range(
            seed
        )

    if regime == "BULL_BREAKOUT":

        return generate_breakout(
            seed,
            "BULL"
        )

    if regime == "BEAR_BREAKOUT":

        return generate_breakout(
            seed,
            "BEAR"
        )

    if regime == "REVERSAL":

        direction = (
            "BULL"
            if seed in (11, 33, 55)
            else "BEAR"
        )

        return generate_reversal(
            seed,
            direction
        )

    raise ValueError(
        f"Unknown regime: {regime}"
    )


# ============================================================
# QWEN
# ============================================================

def run_qwen(features):

    if QwenRegimeAgent is None:

        return None, 0.0

    agent = QwenRegimeAgent()

    started = time.perf_counter()

    result = agent.analyze(
        features
    )

    latency = (
        time.perf_counter()
        - started
    )

    if isinstance(
        result,
        str
    ):

        try:

            result = json.loads(
                result
            )

        except json.JSONDecodeError:

            return None, latency

    if not isinstance(
        result,
        dict
    ):

        return None, latency

    return (
        result.get("regime"),
        latency
    )


# ============================================================
# PRINT FEATURES
# ============================================================

def print_features(features):

    print()
    print("QUANT ENGINE")

    fields = [
        ("Structure", "structure"),
        ("Previous structure", "previous_structure"),
        ("EMA alignment", "ema_alignment"),
        ("Previous EMA", "previous_ema_alignment"),
        ("Trend strength", "trend_strength"),
        ("Volatility", "volatility"),
        ("Breakout", "breakout"),
        ("RSI", "rsi14"),
        ("ADX", "adx14"),
        ("Volume ratio", "volume_ratio"),
        ("ATR expansion", "atr_expansion"),
        ("Quant regime", "regime"),
        ("Quant confidence", "regime_confidence"),
    ]

    for label, key in fields:

        print(
            f"  {label:<22}: "
            f"{features[key]}"
        )

    print()
    print("REVERSAL")

    reversal = features[
        "reversal_analysis"
    ]

    for label, key in [
        ("Score", "score"),
        ("Previous alignment", "previous_alignment"),
        ("Current alignment", "current_alignment"),
        ("Previous structure", "previous_structure"),
        ("Current structure", "current_structure"),
    ]:

        print(
            f"  {label:<22}: "
            f"{reversal[key]}"
        )

    print()
    print("REGIME SCORES")

    for key, value in features[
        "regime_scores"
    ].items():

        print(
            f"  {key:<18}: {value}"
        )


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 78)
    print(
        "       QUANT ENGINE V3 + QWEN REGIME AGENT"
    )
    print(
        "             30-CASE ROBUST VALIDATION"
    )
    print("=" * 78)

    print()
    print(
        f"Seeds       : {SEEDS}"
    )

    print(
        f"Test regimes: {len(REGIMES)}"
    )

    print(
        f"Total cases : "
        f"{len(SEEDS) * len(REGIMES)}"
    )

    print()

    results = []

    # ========================================================
    # RUN CASES
    # ========================================================

    for regime in REGIMES:

        expected = EXPECTED[
            regime
        ]

        for seed in SEEDS:

            case_name = (
                f"{regime} | seed={seed}"
            )

            print(
                f"[{case_name}]"
            )

            try:

                df = generate_case(
                    regime,
                    seed
                )

                if len(df) != N_CANDLES:

                    raise ValueError(
                        f"Expected {N_CANDLES} "
                        f"candles, got {len(df)}"
                    )

                engine = QuantEngine(
                    df
                )

                features = (
                    engine.generate_features()
                )

                quant_regime = features[
                    "regime"
                ]

                quant_pass = (
                    quant_regime
                    == expected
                )

                print_features(
                    features
                )

                print()
                print(
                    f"Expected regime       : "
                    f"{expected}"
                )

                print(
                    f"Quant regime           : "
                    f"{quant_regime}"
                )

                print(
                    f"Quant validation       : "
                    f"{'PASS' if quant_pass else 'FAIL'}"
                )

                qwen_regime = None
                latency = 0.0
                qwen_pass = None

                if QwenRegimeAgent is not None:

                    qwen_regime, latency = (
                        run_qwen(
                            features
                        )
                    )

                    qwen_pass = (
                        qwen_regime
                        == expected
                    )

                    print()
                    print("QWEN")

                    print(
                        f"Qwen regime           : "
                        f"{qwen_regime}"
                    )

                    print(
                        f"Latency               : "
                        f"{latency:.2f}s"
                    )

                    print(
                        f"Validation            : "
                        f"{'PASS' if qwen_pass else 'FAIL'}"
                    )

                else:

                    print()
                    print(
                        "QWEN                  : "
                        "NOT AVAILABLE"
                    )

                final_pass = (
                    quant_pass
                    and (
                        qwen_pass is None
                        or qwen_pass
                    )
                )

                print()
                print(
                    "FINAL STATUS          : "
                    f"{'PASS' if final_pass else 'FAIL'}"
                )

                results.append(
                    CaseResult(
                        name=regime,
                        seed=seed,
                        expected=expected,
                        quant=quant_regime,
                        qwen=qwen_regime,
                        quant_pass=quant_pass,
                        qwen_pass=qwen_pass,
                        latency=latency
                    )
                )

            except Exception as exc:

                print()
                print("ERROR:")
                print(repr(exc))

                results.append(
                    CaseResult(
                        name=regime,
                        seed=seed,
                        expected=expected,
                        quant="ERROR",
                        qwen=None,
                        quant_pass=False,
                        qwen_pass=None,
                        latency=0.0
                    )
                )

            print()
            print("-" * 78)

    # ========================================================
    # SUMMARY
    # ========================================================

    total = len(results)

    quant_passes = sum(
        r.quant_pass
        for r in results
    )

    qwen_available = [
        r
        for r in results
        if r.qwen is not None
    ]

    qwen_passes = sum(
        bool(r.qwen_pass)
        for r in qwen_available
    )

    avg_latency = (
        sum(
            r.latency
            for r in qwen_available
        )
        / len(qwen_available)
        if qwen_available
        else 0.0
    )

    print()
    print("=" * 78)
    print("                           SUMMARY")
    print("=" * 78)

    print()

    print(
        f"Total cases       : {total}"
    )

    print(
        f"Expected          : "
        f"{len(REGIMES)} regimes × "
        f"{len(SEEDS)} seeds"
    )

    print(
        f"Quant accuracy    : "
        f"{quant_passes}/{total} "
        f"({quant_passes / total * 100:.1f}%)"
    )

    if qwen_available:

        print(
            f"Qwen accuracy     : "
            f"{qwen_passes}/{len(qwen_available)} "
            f"({qwen_passes / len(qwen_available) * 100:.1f}%)"
        )

        print(
            f"Average latency   : "
            f"{avg_latency:.2f}s"
        )

    else:

        print(
            "Qwen accuracy     : N/A"
        )

    # ========================================================
    # PER REGIME
    # ========================================================

    print()
    print("REGIME BREAKDOWN")
    print("-" * 78)

    for regime in REGIMES:

        subset = [
            r
            for r in results
            if r.name == regime
        ]

        passes = sum(
            r.quant_pass
            for r in subset
        )

        qwen_subset = [
            r
            for r in subset
            if r.qwen is not None
        ]

        qwen_regime_passes = sum(
            bool(r.qwen_pass)
            for r in qwen_subset
        )

        if qwen_subset:

            print(
                f"{regime:<20} "
                f"Quant={passes}/{len(subset)} "
                f"Qwen={qwen_regime_passes}/{len(qwen_subset)}"
            )

        else:

            print(
                f"{regime:<20} "
                f"Quant={passes}/{len(subset)}"
            )

    # ========================================================
    # CASE MATRIX
    # ========================================================

    print()
    print("CASE MATRIX")
    print("-" * 78)

    print(
        f"{'REGIME':<20}"
        f"{'11':>8}"
        f"{'22':>8}"
        f"{'33':>8}"
        f"{'44':>8}"
        f"{'55':>8}"
    )

    for regime in REGIMES:

        row = []

        for seed in SEEDS:

            match = [
                r
                for r in results
                if (
                    r.name == regime
                    and r.seed == seed
                )
            ]

            if not match:

                row.append("ERR")

            else:

                row.append(
                    "PASS"
                    if match[0].quant_pass
                    else "FAIL"
                )

        print(
            f"{regime:<20}"
            f"{row[0]:>8}"
            f"{row[1]:>8}"
            f"{row[2]:>8}"
            f"{row[3]:>8}"
            f"{row[4]:>8}"
        )

    # ========================================================
    # FAILED CASES
    # ========================================================

    failures = [
        r
        for r in results
        if not r.quant_pass
    ]

    print()
    print("FAILED QUANT CASES")
    print("-" * 78)

    if not failures:

        print("None")

    else:

        for r in failures:

            print(
                f"{r.name:<20} "
                f"seed={r.seed:<3} "
                f"expected={r.expected:<12} "
                f"actual={r.quant}"
            )

    # ========================================================
    # FINAL STATUS
    # ========================================================

    accuracy = (
        quant_passes / total
        if total
        else 0
    )

    print()
    print("=" * 78)

    if accuracy == 1.0:

        print(
            "QUANT STATUS : PASS"
        )

    elif accuracy >= 0.90:

        print(
            "QUANT STATUS : EXCELLENT"
        )

    elif accuracy >= 0.75:

        print(
            "QUANT STATUS : ACCEPTABLE"
        )

    else:

        print(
            "QUANT STATUS : NEEDS IMPROVEMENT"
        )

    print("=" * 78)


if __name__ == "__main__":
    main()