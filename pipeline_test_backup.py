import json
import time
import requests
import numpy as np
import pandas as pd

from quant_engine import QuantEngine


QWEN_URL = "http://127.0.0.1:8080/v1/chat/completions"

MODEL = r"C:\Users\fains\Downloads\Qwen3.5-2B-Trading-Guru.q6_k.gguf"


SYSTEM_PROMPT = """
You are the REGIME AGENT of a cryptocurrency trading system.

Your job is ONLY to classify market regime from pre-calculated quantitative features.

Allowed regimes:

TRENDING
RANGING
BREAKOUT
REVERSAL
HIGH_VOLATILITY

Rules:

- Do not recalculate indicators.
- Trust the supplied quantitative features.
- Do not invent missing information.
- Do not give trade entries.
- Do not give stop loss or take profit.
- Distinguish regime from directional bias.
- Report genuine conflicting evidence.
- Confirmation is NOT a conflict.
- Return ONLY valid JSON.

Required JSON:

{
  "regime": "TRENDING|RANGING|BREAKOUT|REVERSAL|HIGH_VOLATILITY",
  "confidence": 0.0,
  "evidence": [],
  "conflicts": []
}
"""


# ============================================================
# QWEN
# ============================================================

def ask_qwen(features):

    prompt = f"""
Classify this market using ONLY these pre-calculated features.

FEATURE VECTOR:

{json.dumps(features, indent=2)}

Return ONLY JSON.
"""

    payload = {
        "model": MODEL,

        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": prompt
            }
        ],

        "temperature": 0,

        "max_tokens": 300
    }

    start = time.perf_counter()

    response = requests.post(
        QWEN_URL,
        json=payload,
        timeout=120
    )

    latency = time.perf_counter() - start

    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"]

    content = content.strip()

    try:

        result = json.loads(content)

    except json.JSONDecodeError:

        start_json = content.find("{")
        end_json = content.rfind("}")

        if start_json == -1 or end_json == -1:
            raise ValueError(
                "Qwen did not return JSON"
            )

        result = json.loads(
            content[start_json:end_json + 1]
        )

    return result, latency


# ============================================================
# VALIDATION
# ============================================================

VALID_REGIMES = {
    "TRENDING",
    "RANGING",
    "BREAKOUT",
    "REVERSAL",
    "HIGH_VOLATILITY"
}


def validate(result):

    required = {
        "regime",
        "confidence",
        "evidence",
        "conflicts"
    }

    missing = required - set(result)

    if missing:
        return False, f"Missing: {missing}"

    regime = str(
        result["regime"]
    ).upper()

    if regime not in VALID_REGIMES:
        return False, f"Invalid regime: {regime}"

    confidence = result["confidence"]

    if not isinstance(
        confidence,
        (int, float)
    ):
        return False, "Invalid confidence"

    if not 0 <= confidence <= 1:
        return False, "Confidence outside 0-1"

    if not isinstance(
        result["evidence"],
        list
    ):
        return False, "Evidence is not a list"

    if not isinstance(
        result["conflicts"],
        list
    ):
        return False, "Conflicts is not a list"

    return True, "OK"


# ============================================================
# SYNTHETIC MARKET GENERATORS
# ============================================================

def make_market(
    mode,
    n=300,
    seed=42
):

    rng = np.random.default_rng(seed)

    close = np.zeros(n)

    close[0] = 100000

    if mode == "BULL":

        for i in range(1, n):

            close[i] = (
                close[i - 1]
                + 35
                + rng.normal(0, 25)
            )

    elif mode == "BEAR":

        for i in range(1, n):

            close[i] = (
                close[i - 1]
                - 35
                + rng.normal(0, 25)
            )

    elif mode == "RANGE":

        center = 100000

        for i in range(1, n):

            close[i] = (
                center
                + np.sin(i / 5) * 250
                + rng.normal(0, 35)
            )

    elif mode == "BREAKOUT":

        for i in range(1, n):

            if i < 270:

                close[i] = (
                    close[i - 1]
                    + rng.normal(0, 30)
                )

            else:

                close[i] = (
                    close[i - 1]
                    + 180
                    + rng.normal(0, 35)
                )

    elif mode == "REVERSAL":

        for i in range(1, n):

            if i < 250:

                close[i] = (
                    close[i - 1]
                    - 35
                    + rng.normal(0, 25)
                )

            else:

                close[i] = (
                    close[i - 1]
                    + 90
                    + rng.normal(0, 30)
                )

    else:

        raise ValueError(mode)

    high = (
        close
        + rng.uniform(20, 100, n)
    )

    low = (
        close
        - rng.uniform(20, 100, n)
    )

    open_price = (
        close
        + rng.normal(0, 20, n)
    )

    volume = rng.uniform(
        100,
        200,
        n
    )

    # Strong volume during breakout

    if mode == "BREAKOUT":

        volume[-10:] *= 3

    # Strong volume during reversal

    if mode == "REVERSAL":

        volume[-10:] *= 2

    return pd.DataFrame({

        "open": open_price,

        "high": high,

        "low": low,

        "close": close,

        "volume": volume

    })


# ============================================================
# TEST SUITE
# ============================================================

TESTS = [

    ("Bull Trend", "BULL", "TRENDING"),

    ("Bear Trend", "BEAR", "TRENDING"),

    ("Range", "RANGE", "RANGING"),

    ("Breakout", "BREAKOUT", "BREAKOUT"),

    ("Reversal", "REVERSAL", "REVERSAL"),

]


def run():

    print()

    print("=" * 75)

    print(
        "          QUANT ENGINE + QWEN PIPELINE TEST"
    )

    print("=" * 75)

    print()

    passed = 0
    json_valid = 0

    total_latency = 0

    for name, mode, expected in TESTS:

        print()
        print(f"[{name}]")
        print("-" * 75)

        try:

            # ----------------------------------------
            # QUANT ENGINE
            # ----------------------------------------

            df = make_market(
                mode,
                seed=42
            )

            engine = QuantEngine(df)

            features = (
                engine.generate_features()
            )

            # ----------------------------------------
            # QWEN
            # ----------------------------------------

            result, latency = ask_qwen(
                features
            )

            total_latency += latency

            valid, validation = validate(
                result
            )

            if valid:

                json_valid += 1

            regime = str(
                result["regime"]
            ).upper()

            success = (
                valid
                and regime == expected
            )

            if success:

                passed += 1

            print(
                f"Expected regime : {expected}"
            )

            print(
                f"Qwen regime     : {regime}"
            )

            print(
                f"Confidence      : "
                f"{result.get('confidence')}"
            )

            print(
                f"Qwen latency    : "
                f"{latency:.2f}s"
            )

            print(
                f"Quant structure : "
                f"{features['structure']}"
            )

            print(
                f"EMA alignment   : "
                f"{features['ema_alignment']}"
            )

            print(
                f"Trend strength  : "
                f"{features['trend_strength']}"
            )

            print(
                f"Volatility      : "
                f"{features['volatility']}"
            )

            print(
                f"Breakout        : "
                f"{features['breakout']}"
            )

            print(
                f"Validation      : "
                f"{validation}"
            )

            print()

            print("Evidence:")

            for item in result.get(
                "evidence",
                []
            ):

                print(
                    f"  + {item}"
                )

            print()

            print("Conflicts:")

            conflicts = result.get(
                "conflicts",
                []
            )

            if conflicts:

                for item in conflicts:

                    print(
                        f"  ! {item}"
                    )

            else:

                print(
                    "  None"
                )

            print()

            if success:

                print(
                    "STATUS          : PASS"
                )

            else:

                print(
                    "STATUS          : FAIL"
                )

        except Exception as e:

            print(
                f"ERROR           : {e}"
            )

            print(
                "STATUS          : FAIL"
            )

    # ========================================================
    # SUMMARY
    # ========================================================

    accuracy = (
        passed / len(TESTS)
    )

    json_rate = (
        json_valid / len(TESTS)
    )

    average_latency = (
        total_latency / len(TESTS)
    )

    print()

    print("=" * 75)

    print(
        "                           SUMMARY"
    )

    print("=" * 75)

    print(
        f"Pipeline accuracy : "
        f"{accuracy:.0%}"
    )

    print(
        f"Valid JSON rate   : "
        f"{json_rate:.0%}"
    )

    print(
        f"Average latency   : "
        f"{average_latency:.2f}s"
    )

    print()

    if accuracy == 1:

        print(
            "PIPELINE STATUS   : EXCELLENT"
        )

    elif accuracy >= 0.8:

        print(
            "PIPELINE STATUS   : GOOD"
        )

    elif accuracy >= 0.6:

        print(
            "PIPELINE STATUS   : NEEDS WORK"
        )

    else:

        print(
            "PIPELINE STATUS   : POOR"
        )

    print("=" * 75)


if __name__ == "__main__":

    run()