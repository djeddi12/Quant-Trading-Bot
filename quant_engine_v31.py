"""
QUANT ENGINE V3.1 — STABILIZATION LAYER (NON-DESTRUCTIVE)
=========================================================

V3.1 is a STATEFUL POST-PROCESSOR that wraps the frozen V3.0 engine. It does
NOT modify any V3.0 logic. The V3.0 engine remains available as the baseline.

Two orthogonal mechanisms are layered on top of the raw V3.0 output:

  1. REGIME HYSTERESIS (stateful, no future data)
     - A raw regime change is only ACCEPTED after it is confirmed over a
       window of the most recent N raw predictions (confirmation window).
     - The new regime must also beat the CURRENT (stabilized) regime by at
       least `margin` points in the raw score.
     - Once switched, a regime is held for at least `min_duration` candles
       regardless of transient noise (real transitions still override when
       evidence is strong via the margin + confirmation rules).

  2. CONFIDENCE CALIBRATION (empirical, fit on past data only)
     - Platt scaling or isotonic regression fitted on TRAIN/VALIDATION only.
     - Applied to the raw V3.0 (or stabilized) confidence on the test set.

All stabilization uses ONLY candles <= T (the raw engine output at T is
itself leak-free, proven by test_no_lookahead.py). The confirmed regime at
T depends only on raw outputs at T, T-1, T-2, ... so there is NO look-ahead.

Public API (mirrors QuantEngine for drop-in use):
    eng = QuantEngineV31(params=...)
    eng.reset()                       # clear state (start of a file)
    raw = eng.step(df_slice_upto_T)   # feed candles <= T, return stabilized dict
    # OR convenience:
    feat = eng.generate_features(df_slice_upto_T)

The validation harness imports the independent OOS labeler from
pipeline_realdata_test (NOT duplicated) so ground truth stays engine-free.
"""

import math
import numpy as np

from quant_engine import QuantEngine

REGIMES = ["TRENDING", "RANGING", "BREAKOUT", "REVERSAL", "HIGH_VOLATILITY"]


# ============================================================
# 1. STATEFUL HYSTERESIS STABILIZER
# ============================================================

class RegimeStabilizer:
    """Stateful regime smoother. Feed raw V3.0 outputs candle-by-candle.

    Parameters
    ----------
    confirmation : int
        Number of most-recent raw predictions that must agree before a
        regime switch is accepted.
    margin : int
        Minimum raw-score lead the candidate new regime must have over the
        CURRENT stabilized regime (only compared when both present).
    min_duration : int
        Minimum candles a regime is held once entered (debounce).
    """

    def __init__(self, confirmation=3, margin=10, min_duration=3):
        self.confirmation = int(confirmation)
        self.margin = int(margin)
        self.min_duration = int(min_duration)
        self.reset()

    def reset(self):
        self.history = []          # raw regimes (chronological)
        self.stable_history = []   # stabilized regimes
        self.since_switch = 0      # candles since last accepted switch
        self.current = None        # current stabilized regime
        self.current_since = 0

    def _raw_recent(self):
        """Most common raw regime in the confirmation window."""
        if not self.history:
            return None
        window = self.history[-self.confirmation:]
        counts = {r: window.count(r) for r in set(window)}
        # majority (ties -> keep order stability)
        best = max(counts, key=lambda k: (counts[k], -REGIMES.index(k)
                                          if k in REGIMES else 0))
        return best, counts[best], len(window)

    def update(self, raw_regime, raw_scores):
        """Process one raw prediction (at candle T). Returns stabilized regime.

        Uses ONLY self.history (<= T) — no future data.
        """
        self.history.append(raw_regime)

        if self.current is None:
            # first candle: accept
            self.current = raw_regime
            self.since_switch = 0
            self.current_since = len(self.history) - 1
            self.stable_history.append(self.current)
            return self.current

        # Majority vote over the confirmation window.
        res = self._raw_recent()
        if res is None:
            cand = raw_regime
        else:
            cand, cnt, wlen = res
            # require the candidate to dominate the window
            if cnt < max(1, math.ceil(wlen / 2.0)):
                cand = self.current  # no clear majority -> hold
            else:
                cand = cand

        # Score-margin gate: candidate must beat current regime's raw score.
        if cand != self.current:
            cur_score = raw_scores.get(self.current, 0) or 0
            cand_score = raw_scores.get(cand, 0) or 0
            if cand_score - cur_score < self.margin:
                cand = self.current  # not enough margin -> hold

        # Minimum duration gate: do not switch before min_duration elapsed
        # UNLESS the candidate already dominates the entire window AND the
        # margin is large (genuine transition still possible). We keep it
        # simple: enforce min_duration strictly to avoid whipsaw.
        if cand != self.current and self.since_switch < self.min_duration:
            cand = self.current

        if cand != self.current:
            self.current = cand
            self.since_switch = 0
            self.current_since = len(self.history) - 1
        else:
            self.since_switch += 1

        self.stable_history.append(self.current)
        return self.current


# ============================================================
# 2. CONFIDENCE CALIBRATION
# ============================================================

class ConfidenceCalibrator:
    """Empirical calibrator. Fit on past data only; apply to future.

    method: 'platt' (logistic) or 'isotonic'.
    """

    def __init__(self, method="platt"):
        self.method = method
        self.fitted = False
        self._a = 1.0
        self._b = 0.0
        self._iso = None

    def fit(self, raw_confs, correctness):
        raw_confs = np.asarray(raw_confs, dtype=float)
        correctness = np.asarray(correctness, dtype=float)
        if len(raw_confs) < 10:
            self.fitted = False
            return self
        if self.method == "platt":
            # Platt scaling: sigmoid(a * logit-ish + b) via logistic reg on
            # raw confidence. Use raw confidence directly as feature.
            from sklearn.linear_model import LogisticRegression
            X = raw_confs.reshape(-1, 1)
            # add a tiny regularization; clamp feature range
            self._lr = LogisticRegression(C=1.0, max_iter=1000)
            self._lr.fit(X, correctness)
            self.fitted = True
        elif self.method == "isotonic":
            from sklearn.isotonic import IsotonicRegression
            self._iso = IsotonicRegression(
                out_of_bounds="clip", y_min=0.0, y_max=1.0
            )
            self._iso.fit(raw_confs, correctness)
            self.fitted = True
        return self

    def predict(self, raw_conf):
        raw_conf = float(raw_conf)
        if not self.fitted:
            return raw_conf
        if self.method == "platt":
            p = self._lr.predict_proba(np.array([[raw_conf]]))[0, 1]
            return float(p)
        else:
            return float(self._iso.predict(np.array([raw_conf]))[0])


# ============================================================
# 3. V3.1 ENGINE WRAPPER
# ============================================================

class QuantEngineV31:
    """Wraps the frozen V3.0 engine with stabilization + calibration.

    Backwards-compatible: generate_features(df_upto_T) returns the same dict
    shape as QuantEngine.generate_features(), with updated 'regime' and
    'regime_confidence' (stabilized / calibrated).
    """

    VERSION = "3.1"

    def __init__(self, params=None, calibration=None):
        # params: dict(confirmation, margin, min_duration)
        self.params = params or {
            "confirmation": 3,
            "margin": 10,
            "min_duration": 3,
        }
        self.calibration = calibration  # a fitted ConfidenceCalibrator or None
        self._v30 = None                # lazily created per window
        self._stab = None
        self.reset()

    def reset(self):
        self._stab = RegimeStabilizer(
            confirmation=self.params.get("confirmation", 3),
            margin=self.params.get("margin", 10),
            min_duration=self.params.get("min_duration", 3),
        )
        self._last_feat = None

    def step(self, df_upto_T):
        """Feed candles <= T. Returns stabilized feature dict."""
        eng = QuantEngine(df_upto_T)
        feat = eng.generate_features()
        raw_regime = feat["regime"]
        raw_scores = feat.get("regime_scores", {}) or {}
        stab_regime = self._stab.update(raw_regime, raw_scores)

        # calibrated confidence (if a calibrator is attached)
        raw_conf = float(feat.get("regime_confidence", 0.0))
        if self.calibration is not None and self.calibration.fitted:
            conf = self.calibration.predict(raw_conf)
        else:
            conf = raw_conf

        feat["regime"] = stab_regime
        feat["regime_confidence"] = conf
        feat["raw_regime"] = raw_regime
        feat["raw_confidence"] = raw_conf
        feat["stabilized_confidence"] = conf
        self._last_feat = feat
        return feat

    def generate_features(self, df_upto_T):
        return self.step(df_upto_T)


# ============================================================
# 4. STATIC HELPERS (batch evaluation without state reuse across files)
# ============================================================

def stabilize_from_raw(raw_regimes, raw_scores_list, params):
    """Apply the hysteresis stabilizer over PRECOMPUTED raw outputs.

    This avoids re-instantiating the engine for every parameter config
    (the stabilizer is pure stateful logic on stored predictions). No
    future data is used: element i only depends on elements <= i.

    raw_regimes      : list of regime strings (one per candle, chronological)
    raw_scores_list  : list of score dicts aligned with raw_regimes
    returns          : list of stabilized regimes (same length)
    """
    stab = RegimeStabilizer(
        confirmation=params.get("confirmation", 3),
        margin=params.get("margin", 10),
        min_duration=params.get("min_duration", 3),
    )
    out = []
    for r, sc in zip(raw_regimes, raw_scores_list):
        out.append(stab.update(r, sc))
    return out


def evaluate_series(df, params, calibrator=None, engine_cls=QuantEngineV31):
    """Run V3.1 over a full df (chronological). Returns list of feature dicts.

    df assumed already sorted, indices 0..n-1. Evaluates every candle after
    MIN_HISTORY. Each candle T uses ONLY df.iloc[:T+1].
    """
    from pipeline_realdata_test import MIN_HISTORY
    eng = engine_cls(params=params, calibration=calibrator)
    out = []
    n = len(df)
    for T in range(n):
        if T < MIN_HISTORY:
            out.append(None)
            continue
        window = df.iloc[: T + 1].reset_index(drop=True)
        try:
            feat = eng.step(window)
        except Exception as e:
            out.append({"error": str(e)[:120], "T": T})
            continue
        feat["T"] = T
        out.append(feat)
    return out
