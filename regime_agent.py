import json
import re
import time
import requests

QWEN_URL = "http://127.0.0.1:8080/v1/chat/completions"
MODEL = r"C:\Users\fains\Downloads\Qwen3.5-2B-Trading-Guru.q6_k.gguf"

ALLOWED_REGIMES = {
    "TRENDING",
    "RANGING",
    "BREAKOUT",
    "REVERSAL",
    "HIGH_VOLATILITY",
}


SYSTEM_PROMPT = """
You are the REGIME AGENT inside a professional cryptocurrency trading system.

Your ONLY task is to classify the CURRENT MARKET REGIME.

Allowed regimes:
- TRENDING
- RANGING
- BREAKOUT
- REVERSAL
- HIGH_VOLATILITY

IMPORTANT RULES:

1. Use ONLY the supplied market data.
2. Never invent missing indicators or events.
3. Do NOT give LONG or SHORT recommendations.
4. Do NOT provide entry, stop loss, take profit, or position sizing.
5. Distinguish the CURRENT regime from the directional bias.
6. Conflicting signals MUST be reported in "conflicts".
7. If bullish divergence exists during a bearish trend, report it as a conflict.
8. If bearish divergence exists during a bullish trend, report it as a conflict.
9. A liquidity sweep that conflicts with the dominant trend MUST be reported.
10. High volatility alone does not automatically mean REVERSAL.
11. RSI overbought/oversold alone does not determine the regime.
12. Do not treat higher-timeframe bias alone as proof of the current regime.
13. Confidence must reflect uncertainty and conflicting evidence.
14. Return ONLY valid JSON.
15. Do not use Markdown.
16. Do not add fields outside the required schema.

Required schema:

{
  "regime": "TRENDING|RANGING|BREAKOUT|REVERSAL|HIGH_VOLATILITY",
  "confidence": 0.0,
  "evidence": [
    "evidence 1",
    "evidence 2"
  ],
  "conflicts": [
    "conflict 1"
  ]
}
"""


def extract_json(text: str):
    """
    Extract the first JSON object from the model response.
    """
    text = text.strip()

    # Direct JSON
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # JSON embedded in other text
    match = re.search(r"\{.*\}", text, re.DOTALL)

    if not match:
        raise ValueError("No JSON object found in model response")

    return json.loads(match.group(0))


def validate_result(result):
    """
    Validate the model output.
    """

    required = {
        "regime",
        "confidence",
        "evidence",
        "conflicts",
    }

    missing = required - set(result.keys())

    if missing:
        return False, f"Missing fields: {sorted(missing)}"

    regime = str(result["regime"]).upper()

    if regime not in ALLOWED_REGIMES:
        return False, f"Invalid regime: {regime}"

    try:
        confidence = float(result["confidence"])
    except (TypeError, ValueError):
        return False, "Confidence is not numeric"

    if not 0 <= confidence <= 1:
        return False, "Confidence must be between 0 and 1"

    if not isinstance(result["evidence"], list):
        return False, "Evidence must be a list"

    if not isinstance(result["conflicts"], list):
        return False, "Conflicts must be a list"

    return True, "OK"


def analyze_market(market_data):

    user_prompt = f"""
Classify the current market regime from the following data.

MARKET DATA:

{json.dumps(market_data, indent=2)}

Remember:
- Current regime is not the same thing as bullish/bearish bias.
- Detect conflicting signals.
- If conflicts exist, list them.
- Return ONLY valid JSON.
"""

    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": user_prompt,
            },
        ],
        "temperature": 0,
        "max_tokens": 350,
    }

    start = time.perf_counter()

    response = requests.post(
        QWEN_URL,
        json=payload,
        timeout=120,
    )

    elapsed = time.perf_counter() - start

    response.raise_for_status()

    raw = response.json()["choices"][0]["message"]["content"]

    result = extract_json(raw)

    valid, validation_message = validate_result(result)

    return {
        "result": result,
        "valid": valid,
        "validation": validation_message,
        "latency": elapsed,
        "raw": raw,
    }


# ============================================================
# TEST DATA
# ============================================================

TEST_CASES = [

    {
        "name": "1. Clear Bullish Trend",
        "expected": "TRENDING",

        "data": {
            "symbol": "BTCUSDT",
            "timeframe": "15m",

            "trend_strength": "STRONG",
            "adx_state": "HIGH",
            "ema_alignment": "BULLISH",
            "price_location": "ABOVE_EMA20_EMA50_EMA200",

            "structure": "HH-HL",

            "volatility": "NORMAL",
            "volume_state": "ELEVATED",

            "breakout": False,
            "reversal_evidence": False,

            "higher_timeframe_bias": "BULLISH",
            "divergence": "NONE",
            "liquidity_event": "NONE"
        }
    },

    {
        "name": "2. Clear Bearish Trend",
        "expected": "TRENDING",

        "data": {
            "symbol": "ETHUSDT",
            "timeframe": "15m",

            "trend_strength": "STRONG",
            "adx_state": "HIGH",
            "ema_alignment": "BEARISH",
            "price_location": "BELOW_EMA20_EMA50_EMA200",

            "structure": "LH-LL",

            "volatility": "NORMAL",
            "volume_state": "ELEVATED",

            "breakout": False,
            "reversal_evidence": False,

            "higher_timeframe_bias": "BEARISH",
            "divergence": "NONE",
            "liquidity_event": "NONE"
        }
    },

    {
        "name": "3. Clear Range",
        "expected": "RANGING",

        "data": {
            "symbol": "BTCUSDT",
            "timeframe": "15m",

            "trend_strength": "WEAK",
            "adx_state": "LOW",
            "ema_alignment": "FLAT",
            "price_location": "INSIDE_RANGE",

            "structure": "EQUAL_HIGH_EQUAL_LOW",

            "volatility": "LOW",
            "volume_state": "LOW",

            "breakout": False,
            "reversal_evidence": False,

            "higher_timeframe_bias": "NEUTRAL",
            "divergence": "NONE",
            "liquidity_event": "NONE"
        }
    },

    {
        "name": "4. Clear Breakout",
        "expected": "BREAKOUT",

        "data": {
            "symbol": "SOLUSDT",
            "timeframe": "15m",

            "trend_strength": "INCREASING",
            "adx_state": "RISING",
            "ema_alignment": "BULLISH",
            "price_location": "ABOVE_PREVIOUS_RESISTANCE",

            "structure": "BREAK_OF_STRUCTURE",

            "volatility": "EXPANDING",
            "volume_state": "VERY_HIGH",

            "breakout": True,
            "reversal_evidence": False,

            "higher_timeframe_bias": "BULLISH",
            "divergence": "NONE",
            "liquidity_event": "BUY_SIDE_LIQUIDITY_BROKEN"
        }
    },

    {
        "name": "5. Clear Reversal",
        "expected": "REVERSAL",

        "data": {
            "symbol": "BTCUSDT",
            "timeframe": "15m",

            "trend_strength": "WEAKENING",
            "adx_state": "FALLING",
            "ema_alignment": "TRANSITIONING",
            "price_location": "RECLAIMING_KEY_LEVEL",

            "structure": "LL_TO_HL",

            "volatility": "HIGH",
            "volume_state": "ELEVATED",

            "breakout": False,
            "reversal_evidence": True,

            "higher_timeframe_bias": "BEARISH",
            "divergence": "STRONG_BULLISH",
            "liquidity_event": "SELL_SIDE_SWEPT",

            "recent_event": "Bearish trend weakened and market structure shifted bullish"
        }
    }
]

def run_tests():

    print("\n")
    print("=" * 75)
    print("             REGIME AGENT V2 - TEST SUITE")
    print("=" * 75)

    passed = 0
    valid_json = 0
    conflict_detected = 0
    total_latency = 0

    results = []

    for case in TEST_CASES:

        print(f"\n[{case['name']}]")
        print("-" * 75)

        try:

            output = analyze_market(case["data"])

            result = output["result"]

            total_latency += output["latency"]

            if output["valid"]:
                valid_json += 1

            regime = str(result.get("regime", "")).upper()

            expected = case["expected"]

            regime_ok = regime == expected

            if regime_ok:
                passed += 1

            conflicts = result.get("conflicts", [])

            if conflicts:
                conflict_detected += 1

            status = "PASS" if regime_ok else "FAIL"

            print(f"Expected : {expected}")
            print(f"Got      : {regime}")
            print(f"Confidence: {result.get('confidence')}")
            print(f"Conflicts : {len(conflicts)}")
            print(f"Latency   : {output['latency']:.2f}s")
            print(f"Status    : {status}")

            print("\nEvidence:")
            for item in result.get("evidence", []):
                print(f"  + {item}")

            print("\nConflicts:")
            if conflicts:
                for item in conflicts:
                    print(f"  ! {item}")
            else:
                print("  None")

            results.append({
                "name": case["name"],
                "expected": expected,
                "got": regime,
                "passed": regime_ok,
                "valid_json": output["valid"],
                "conflicts": len(conflicts),
                "latency": output["latency"],
            })

        except Exception as e:

            print(f"ERROR: {e}")

            results.append({
                "name": case["name"],
                "expected": case["expected"],
                "got": "ERROR",
                "passed": False,
                "valid_json": False,
                "conflicts": 0,
                "latency": 0,
            })

    print("\n")
    print("=" * 75)
    print("                         SUMMARY")
    print("=" * 75)

    accuracy = passed / len(TEST_CASES)
    json_rate = valid_json / len(TEST_CASES)

    conflict_cases = [2, 4, 5]

    print(f"Regime accuracy       : {accuracy:.0%}")
    print(f"Valid JSON rate       : {json_rate:.0%}")
    print(f"Conflict cases found  : {conflict_detected}/{len(conflict_cases)}")

    if total_latency:
        print(f"Average latency       : {total_latency / len(TEST_CASES):.2f}s")

    print()

    if accuracy == 1:
        print("REGIME CLASSIFICATION: EXCELLENT")
    elif accuracy >= 0.8:
        print("REGIME CLASSIFICATION: GOOD")
    elif accuracy >= 0.6:
        print("REGIME CLASSIFICATION: NEEDS IMPROVEMENT")
    else:
        print("REGIME CLASSIFICATION: POOR")

    print("=" * 75)


if __name__ == "__main__":
    run_tests()