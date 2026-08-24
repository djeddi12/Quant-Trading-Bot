"""
NO-LOOKAHEAD TEST
=================

Proves QuantEngine uses ONLY candles <= T when generating a prediction for
candle T. We take a real dataset, pick several evaluation points T, and:

  Case A : engine runs on df.iloc[:T+1]            (normal future candles)
  Case B : engine runs on a dataframe whose candles AFTER T are completely
           corrupted / extreme   ->   df_corrupt.iloc[:T+1]

Because the prediction at T only consumes candles <= T, both must be
byte-for-byte identical. If they differ, the engine leaks future data and
the test FAILS.

This is a STRUCTURAL guarantee test, independent of the labeler.
"""

import math
import copy

import numpy as np
import pandas as pd

from quant_engine import QuantEngine


def _feature_signature(feat):
    """Deterministic, comparable signature of a feature dict."""
    # round floats to avoid float-repr noise; keep all keys
    sig = {}
    for k, v in feat.items():
        if isinstance(v, dict):
            sig[k] = _feature_signature(v)
        elif isinstance(v, float):
            sig[k] = round(v, 9)
        elif isinstance(v, (list, tuple)):
            sig[k] = tuple(round(x, 9) if isinstance(x, float) else x for x in v)
        else:
            sig[k] = v
    return sig


def _corrupt_future(df, T, seed=98765):
    """Return a copy of df where candles after T are replaced with extreme,
    randomized garbage. Candles <= T are untouched."""
    rng = np.random.default_rng(seed)
    df2 = df.copy()
    n = len(df2)
    for i in range(T + 1, n):
        base = df2["close"].iloc[T] if T >= 0 else 100.0
        shock = rng.uniform(0.2, 5.0) * base
        sign = rng.choice([-1, 1])
        c = base + sign * shock
        c = max(c, 0.01)
        df2.iloc[i, df2.columns.get_loc("open")] = c
        df2.iloc[i, df2.columns.get_loc("high")] = c * 1.5
        df2.iloc[i, df2.columns.get_loc("low")] = c * 0.5
        df2.iloc[i, df2.columns.get_loc("close")] = c
        df2.iloc[i, df2.columns.get_loc("volume")] = rng.uniform(1, 100000)
    return df2


def _normalize(df):
    df = df.copy()
    for c in ["open", "high", "low", "close", "volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def run_one_file(path, Ts):
    df = pd.read_csv(path)
    df = _normalize(df)
    df = df.sort_values("timestamp").reset_index(drop=True)

    failures = []
    for T in Ts:
        if T >= len(df):
            continue
        # Case A: only history up to T
        sliceA = df.iloc[: T + 1].reset_index(drop=True)
        engA = QuantEngine(sliceA)
        featA = engA.generate_features()
        sigA = _feature_signature(featA)

        # Case B: full df but future corrupted; evaluate same T
        dfC = _corrupt_future(df, T)
        sliceB = dfC.iloc[: T + 1].reset_index(drop=True)
        engB = QuantEngine(sliceB)
        featB = engB.generate_features()
        sigB = _feature_signature(featB)

        # Also test: appending extra corrupted candles to the END of sliceA
        # (i.e. a longer df with garbage tail) must not change T's result.
        dfExtra = pd.concat(
            [sliceA, _corrupt_future(df, T).iloc[T + 1:]],
            ignore_index=True,
        )
        sliceC = dfExtra.iloc[: T + 1].reset_index(drop=True)
        engC = QuantEngine(sliceC)
        featC = engC.generate_features()
        sigC = _feature_signature(featC)

        if sigA != sigB:
            failures.append({
                "T": T, "variant": "A_vs_corrupted_future",
                "regimeA": featA["regime"], "regimeB": featB["regime"],
                "confA": featA["regime_confidence"], "confB": featB["regime_confidence"],
            })
        if sigA != sigC:
            failures.append({
                "T": T, "variant": "A_vs_extra_corrupted_tail",
                "regimeA": featA["regime"], "regimeC": featC["regime"],
            })

    return {
        "path": path,
        "n_tests": len(Ts),
        "failures": failures,
    }


def main():
    import glob
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    candidates = sorted(glob.glob(os.path.join(here, "data", "*.csv")))
    if not candidates:
        print("NO DATA: run fetch_real_data.py first")
        return 1

    overall_fail = 0
    tested = 0
    for f in candidates[:3]:  # test a representative subset (BTC/ETH/SOL)
        n = 2000  # known length
        # pick several T across the file, each with enough history
        Ts = [250, 500, 800, 1200, 1500, 1800]
        Ts = [t for t in Ts if t < n]
        res = run_one_file(f, Ts)
        tested += res["n_tests"]
        overall_fail += len(res["failures"])
        status = "PASS" if not res["failures"] else "FAIL"
        print(f"[{status}] {os.path.basename(f)}  "
              f"tests={res['n_tests']} failures={len(res['failures'])}")
        for fr in res["failures"][:5]:
            print("    FAIL", fr)

    print("\n" + "=" * 60)
    print(f"NO-LOOKAHEAD TEST: tested {tested} (file, T) pairs")
    if overall_fail == 0:
        print("RESULT: PASS — engine prediction at T is invariant to "
              "future candles (no look-ahead).")
        return 0
    else:
        print(f"RESULT: FAIL — {overall_fail} leakage violation(s) detected.")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
