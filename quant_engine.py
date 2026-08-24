import numpy as np
import pandas as pd


class QuantEngine:

    VERSION = "3.0"

    def __init__(self, df: pd.DataFrame):

        self.df = df.copy()

        required = {
            "open",
            "high",
            "low",
            "close",
            "volume"
        }

        missing = required - set(self.df.columns)

        if missing:
            raise ValueError(
                f"Missing columns: {sorted(missing)}"
            )

        if len(self.df) < 200:
            raise ValueError(
                "At least 200 candles are required"
            )

        self._calculate_indicators()

    # =========================================================
    # INDICATORS
    # =========================================================

    def _calculate_indicators(self):

        df = self.df

        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        # -----------------------------------------------------
        # EMA
        # -----------------------------------------------------

        df["ema20"] = close.ewm(
            span=20,
            adjust=False
        ).mean()

        df["ema50"] = close.ewm(
            span=50,
            adjust=False
        ).mean()

        df["ema200"] = close.ewm(
            span=200,
            adjust=False
        ).mean()

        # -----------------------------------------------------
        # RSI
        # -----------------------------------------------------

        delta = close.diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1 / 14,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1 / 14,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(
            0,
            np.nan
        )

        df["rsi14"] = (
            100 - (100 / (1 + rs))
        ).fillna(50)

        # -----------------------------------------------------
        # ATR
        # -----------------------------------------------------

        previous_close = close.shift(1)

        tr = pd.concat(
            [
                high - low,
                (high - previous_close).abs(),
                (low - previous_close).abs()
            ],
            axis=1
        ).max(axis=1)

        df["tr"] = tr

        df["atr14"] = tr.rolling(
            14
        ).mean()

        # -----------------------------------------------------
        # ADX
        # -----------------------------------------------------

        up_move = high.diff()
        down_move = -low.diff()

        plus_dm = np.where(
            (up_move > down_move)
            & (up_move > 0),
            up_move,
            0
        )

        minus_dm = np.where(
            (down_move > up_move)
            & (down_move > 0),
            down_move,
            0
        )

        atr = df["atr14"].replace(
            0,
            np.nan
        )

        plus_dm_series = pd.Series(
            plus_dm,
            index=df.index
        )

        minus_dm_series = pd.Series(
            minus_dm,
            index=df.index
        )

        plus_di = (
            100
            * plus_dm_series.rolling(14).mean()
            / atr
        )

        minus_di = (
            100
            * minus_dm_series.rolling(14).mean()
            / atr
        )

        denominator = (
            plus_di + minus_di
        ).replace(
            0,
            np.nan
        )

        dx = (
            100
            * (plus_di - minus_di).abs()
            / denominator
        )

        df["adx14"] = dx.rolling(
            14
        ).mean()

        # -----------------------------------------------------
        # Volume ratio
        #
        # IMPORTANT:
        # Current candle volume is compared with PREVIOUS
        # candles, not with a rolling average containing itself.
        # -----------------------------------------------------

        previous_volume_mean = (
            volume.shift(1)
            .rolling(20)
            .mean()
        )

        df["volume_ratio"] = (
            volume
            / previous_volume_mean.replace(
                0,
                np.nan
            )
        )

        # -----------------------------------------------------
        # ATR percentage
        # -----------------------------------------------------

        df["atr_percent"] = (
            df["atr14"]
            / close
            * 100
        )

        # -----------------------------------------------------
        # ATR expansion
        # -----------------------------------------------------

        previous_atr = (
            df["atr14"]
            .shift(1)
            .rolling(30)
            .mean()
        )

        df["atr_expansion"] = (
            df["atr14"]
            / previous_atr.replace(
                0,
                np.nan
            )
        )

        self.df = (
            df
            .replace(
                [np.inf, -np.inf],
                np.nan
            )
            .dropna()
            .copy()
        )

    # =========================================================
    # EMA ALIGNMENT
    # =========================================================

    @staticmethod
    def _alignment_from_row(row):

        price = float(row["close"])

        e20 = float(row["ema20"])
        e50 = float(row["ema50"])
        e200 = float(row["ema200"])

        if (
            price > e20
            and e20 > e50
            and e50 > e200
        ):
            return "BULLISH"

        if (
            price < e20
            and e20 < e50
            and e50 < e200
        ):
            return "BEARISH"

        return "MIXED"

    @staticmethod
    def _fast_alignment_from_row(row):
        """
        FAST directional alignment, using only the short EMAs
        (ema20 / ema50) plus price. This turns around in ~20-40
        candles, so it reflects a RECENT directional change --
        unlike the full alignment (which includes ema200 and lags
        ~100-150 candles). Used by reversal detection.
        """
        price = float(row["close"])
        e20 = float(row["ema20"])
        e50 = float(row["ema50"])

        if price > e20 and e20 > e50:
            return "BULLISH"

        if price < e20 and e20 < e50:
            return "BEARISH"

        return "MIXED"

    def _ema_alignment(self):

        return self._alignment_from_row(
            self.df.iloc[-1]
        )

    # =========================================================
    # HISTORICAL ALIGNMENT
    #
    # This is important for REVERSAL detection.
    # =========================================================

    def _historical_alignment(self, lookback=20):

        if len(self.df) <= lookback:

            return "MIXED"

        row = self.df.iloc[
            -1 - lookback
        ]

        return self._alignment_from_row(
            row
        )

    # =========================================================
    # STRUCTURE
    # =========================================================

    def _structure_for_df(
        self,
        data,
        window=20
    ):

        if len(data) < window:

            return "MIXED"

        recent = data.tail(window)

        half = window // 2

        first_half = recent.iloc[
            :half
        ]

        second_half = recent.iloc[
            half:
        ]

        high_1 = first_half["high"].max()
        high_2 = second_half["high"].max()

        low_1 = first_half["low"].min()
        low_2 = second_half["low"].min()

        higher_high = high_2 > high_1
        higher_low = low_2 > low_1

        lower_high = high_2 < high_1
        lower_low = low_2 < low_1

        if higher_high and higher_low:

            return "HH-HL"

        if lower_high and lower_low:

            return "LH-LL"

        return "MIXED"

    def _structure(self):

        return self._structure_for_df(
            self.df,
            20
        )

    def _previous_structure(self):

        if len(self.df) < 45:

            return "MIXED"

        previous = self.df.iloc[
            :-10
        ]

        return self._structure_for_df(
            previous,
            20
        )

    # =========================================================
    # MULTI-HORIZON ALIGNMENT / STRUCTURE
    #
    # Used by reversal detection. `lookback` is the number of
    # rows BEFORE the final candle: 0 -> current candle,
    # 25 -> ~25 candles ago, 55 -> ~55 candles ago.
    # =========================================================

    def _alignment_at(self, lookback=0):

        if lookback <= 0:
            row = self.df.iloc[-1]
        else:
            if len(self.df) <= lookback:
                return "MIXED"
            row = self.df.iloc[-1 - lookback]

        return self._alignment_from_row(row)

    def _structure_at(self, lookback=0, window=20):

        if lookback <= 0:
            data = self.df
        else:
            if len(self.df) < lookback + window:
                return "MIXED"
            data = self.df.iloc[: -lookback]

        return self._structure_for_df(data, window)

    def _fast_alignment_at(self, lookback=0):
        """
        Fast alignment (ema20/ema50 + price) at a past horizon.
        See _fast_alignment_from_row for why this is used for
        reversal detection instead of the full (ema200) alignment.
        """
        if lookback <= 0:
            row = self.df.iloc[-1]
        else:
            if len(self.df) <= lookback:
                return "MIXED"
            row = self.df.iloc[-1 - lookback]

        return self._fast_alignment_from_row(row)

    # =========================================================
    # TREND STRENGTH
    # =========================================================

    def _trend_strength(self):

        adx = float(
            self.df.iloc[-1]["adx14"]
        )

        if adx >= 35:

            return "STRONG"

        if adx >= 25:

            return "MODERATE"

        return "WEAK"

    # =========================================================
    # VOLATILITY
    # =========================================================

    def _volatility(self):

        atr_pct = float(
            self.df.iloc[-1]["atr_percent"]
        )

        historical = (
            self.df[
                "atr_percent"
            ]
            .tail(100)
        )

        p75 = historical.quantile(
            0.75
        )

        p90 = historical.quantile(
            0.90
        )

        if atr_pct >= p90:

            return "EXTREME"

        if atr_pct >= p75:

            return "HIGH"

        return "NORMAL"

    # =========================================================
    # BREAKOUT DETECTION V3
    # =========================================================

    def _breakout(self):

        df = self.df

        if len(df) < 40:

            return "NONE"

        row = df.iloc[-1]

        # -----------------------------------------------------
        # Previous resistance/support.
        #
        # EXCLUDE current candle.
        # -----------------------------------------------------

        previous = df.iloc[-21:-1]

        resistance = float(
            previous["high"].max()
        )

        support = float(
            previous["low"].min()
        )

        close = float(
            row["close"]
        )

        high = float(
            row["high"]
        )

        low = float(
            row["low"]
        )

        atr = float(
            row["atr14"]
        )

        volume_ratio = float(
            row["volume_ratio"]
        )

        atr_expansion = float(
            row["atr_expansion"]
        )

        # -----------------------------------------------------
        # Price displacement
        # -----------------------------------------------------

        bullish_distance = (
            close - resistance
        )

        bearish_distance = (
            support - close
        )

        bullish_displacement = (
            bullish_distance
            >= atr * 0.03
        )

        bearish_displacement = (
            bearish_distance
            >= atr * 0.03
        )

        # -----------------------------------------------------
        # Intrabar confirmation
        # -----------------------------------------------------

        bullish_intrabar = (
            high > resistance
            and close > resistance
        )

        bearish_intrabar = (
            low < support
            and close < support
        )

        # -----------------------------------------------------
        # Volume confirmation
        #
        # Current candle is compared against previous volume.
        # -----------------------------------------------------

        volume_confirmed = (
            volume_ratio >= 1.20
        )

        # -----------------------------------------------------
        # ATR expansion
        # -----------------------------------------------------

        volatility_confirmed = (
            atr_expansion >= 1.05
        )

        # -----------------------------------------------------
        # Bullish breakout
        # -----------------------------------------------------

        bullish_score = 0

        if bullish_intrabar:
            bullish_score += 2

        if bullish_displacement:
            bullish_score += 1

        if volume_confirmed:
            bullish_score += 2

        if volatility_confirmed:
            bullish_score += 1

        # -----------------------------------------------------
        # Bearish breakout
        # -----------------------------------------------------

        bearish_score = 0

        if bearish_intrabar:
            bearish_score += 2

        if bearish_displacement:
            bearish_score += 1

        if volume_confirmed:
            bearish_score += 2

        if volatility_confirmed:
            bearish_score += 1

        # Require strong price confirmation.
        #
        # Volume alone is never enough.
        # -----------------------------------------------------

        if (
            bullish_score >= 4
            and bullish_intrabar
        ):

            return "BULLISH_BREAKOUT"

        if (
            bearish_score >= 4
            and bearish_intrabar
        ):

            return "BEARISH_BREAKOUT"

        return "NONE"

    # =========================================================
    # REVERSAL DETECTION
    # =========================================================

    # =========================================================
    # REVERSAL DETECTION  (RECENT TRANSITION STATE)
    #
    # A reversal is NOT "the market currently looks bullish". It is
    # "the market RECENTLY flipped direction". We therefore compare
    # the CURRENT state against several PAST horizons (recent -> deep)
    # and look for an EMA-direction reversal that is still recent.
    #
    # Key properties:
    #   * The reversal must be RECENT: evidence decays with the age
    #     of the direction change, so an old flip that has since
    #     become an established trend scores low (becomes TRENDING).
    #   * The reversal must be CONFIRMED: an EMA flip alone is weak;
    #     structure flip, momentum extreme, or volume expansion add
    #     conviction.
    #   * No future data is used (all horizons look at past candles).
    # =========================================================

    def _reversal_features(self):

        # Horizons (candles before the final candle) at which we
        # sample the historical regime. Nearest first.
        HORIZONS = [25, 55, 90, 120, 150]

        # Current state.
        current_alignment = self._fast_alignment_at(0)
        current_structure = self._structure_at(0)

        row = self.df.iloc[-1]

        rsi = float(row["rsi14"])
        volume_ratio = float(row["volume_ratio"])
        adx = float(row["adx14"])
        atr_expansion = float(row["atr_expansion"])

        score = 0
        evidence = []
        transition_gap = None  # candles since the direction flip

        def _sign(align):
            if align == "BULLISH":
                return 1
            if align == "BEARISH":
                return -1
            return 0

        current_sign = _sign(current_alignment)

        # -----------------------------------------------------
        # 1. Find the most RECENT EMA-direction reversal.
        #
        # Walk backwards: the first past horizon whose EMA sign is
        # OPPOSITE to the current sign marks where the old regime
        # still lived. The gap (how long ago) drives the recency
        # decay. We stop at the NEAREST old-direction candle so an
        # established old trend is preferred over a brief wobble.
        # -----------------------------------------------------

        if current_sign != 0:

            for h in HORIZONS:

                past_align = self._fast_alignment_at(h)
                past_sign = _sign(past_align)

                if past_sign == -current_sign:

                    transition_gap = h
                    break

        # ----------------------------------------------------- 
        # 2. Directional confirmation.
        #
        # A genuine reversal requires the PRICE to have actually
        # moved in the new direction over the transition window. A
        # volatility shock can flip the fast EMA / market structure
        # without any real direction change (high noise around the
        # same underlying drift); such a wobble must NOT be read as a
        # regime reversal. We confirm by checking that the net close
        # return from the transition point to the present has the same
        # sign as the new (current) alignment. All data is historical
        # (past candles only) -- no look-ahead.
        # ----------------------------------------------------- 

        genuine_transition = False

        if transition_gap is not None:

            hist_idx = max(
                0,
                len(self.df) - 1 - transition_gap
            )

            close_then = float(
                self.df.iloc[hist_idx]["close"]
            )

            close_now = float(row["close"])

            net_ret = (
                (close_now / close_then - 1.0)
                if close_then > 0
                else 0.0
            )

            genuine_transition = (
                (current_sign > 0 and net_ret > 0)
                or (current_sign < 0 and net_ret < 0)
            )

            if not genuine_transition:

                evidence.append(
                    "EMA/structure flip without a net directional "
                    "move over the transition window "
                    "(volatility wobble, not a reversal)"
                )

        # ----------------------------------------------------- 
        # 3. Recency decay.
        #
        # Reverse transitions that happened long ago have already
        # "settled" into the new regime and must NOT keep firing as
        # REVERSAL forever. Recent flips keep most of their weight.
        # Only a GENUINE (direction-confirmed) transition is credited;
        # a volatility wobble earns no reversal weight at all.
        # ----------------------------------------------------- 

        if transition_gap is not None and genuine_transition:

            # Steeper recency decay than before: a flip ~120 candles
            # ago has already decayed to its floor, so an old
            # transition settles back into TRENDING (the gate in
            # _select_regime also requires gap <= 90). Base weight 80
            # keeps a genuinely recent, confirmed flip well above the
            # selection threshold.
            recency = max(
                0.15,
                1.0 - transition_gap / 120.0
            )

            old_word = (
                "bearish"
                if current_sign > 0
                else "bullish"
            )

            score += 80 * recency
            evidence.append(
                f"EMA direction flipped from {old_word} "
                f"~{transition_gap} candles ago "
                f"(recency {recency:.2f})"
            )

        # ----------------------------------------------------- 
        # 4. Structure reversal (a price-ACTION direction change).
        #
        # We compare the structure window at the transition
        # (transition_gap candles ago, where the OLD regime still
        # lived) against the CURRENT structure. Using the detected
        # transition location (instead of a fixed 25-candle horizon)
        # means we always compare old-regime structure vs new-regime
        # structure regardless of where the flip happened. If the
        # flip is very recent we fall back to a short horizon so we
        # still capture a near-term structure shift.
        #
        # The structure flip is only credited when the transition is
        # GENUINE (direction-confirmed); a volatility wobble that
        # briefly distorts structure must not earn reversal credit.
        # ----------------------------------------------------- 

        structure_lookback = (
            transition_gap
            if transition_gap is not None
            else 25
        )
        if structure_lookback < 25:
            structure_lookback = 25

        prev_structure = self._structure_at(structure_lookback)
        recent_structure = current_structure

        if (
            genuine_transition
            and prev_structure == "LH-LL"
            and recent_structure == "HH-HL"
        ):

            score += 35
            evidence.append(
                "Bearish structure shifted to HH-HL"
            )

        elif (
            genuine_transition
            and prev_structure == "HH-HL"
            and recent_structure == "LH-LL"
        ):

            score += 35
            evidence.append(
                "Bullish structure shifted to LH-LL"
            )

        # -----------------------------------------------------
        # 4. Momentum exhaustion at the turn.
        #
        # An extreme RSI shows the prior impulse ran out of steam,
        # which is exactly when reversals begin.
        # -----------------------------------------------------

        if rsi >= 70:
            score += 10
            evidence.append(
                "Bullish-side momentum extreme"
            )

        elif rsi <= 30:
            score += 10
            evidence.append(
                "Bearish-side momentum extreme"
            )

        # -----------------------------------------------------
        # 5. Volume expansion supports a genuine regime turn.
        # -----------------------------------------------------

        if volume_ratio >= 1.30:
            score += 10
            evidence.append(
                "Volume expansion supports transition"
            )

        # -----------------------------------------------------
        # 6. Volatility expansion confirms the regime transition.
        # -----------------------------------------------------

        if atr_expansion >= 1.10:
            score += 5
            evidence.append(
                "ATR expansion confirms regime transition"
            )

        return {
            "score": score,
            "evidence": evidence,
            "previous_alignment":
                self._fast_alignment_at(25),
            "current_alignment": current_alignment,
            "previous_structure": prev_structure,
            "current_structure": recent_structure,
            "transition_gap": transition_gap
        }

    # =========================================================
    # REGIME SCORING
    # =========================================================

    def _calculate_scores(
        self,
        alignment,
        structure,
        trend_strength,
        volatility,
        breakout,
        rsi,
        adx,
        volume_ratio,
        reversal_info,
        fast_alignment
    ):

        scores = {

            "TRENDING": 0,

            "RANGING": 0,

            "BREAKOUT": 0,

            "REVERSAL": 0,

            "HIGH_VOLATILITY": 0

        }

        evidence = {

            key: []
            for key in scores

        }

        conflicts = []

        # =====================================================
        # TRENDING
        # =====================================================

        if alignment in (
            "BULLISH",
            "BEARISH"
        ):

            scores["TRENDING"] += 25

            evidence[
                "TRENDING"
            ].append(
                "Clear EMA alignment"
            )

        if structure in (
            "HH-HL",
            "LH-LL"
        ):

            # A directional market structure only confirms a TREND
            # when EMA alignment agrees. With a MIXED alignment a
            # HH-HL / LH-LL pattern is just local oscillation inside
            # a range, so it earns no TRENDING credit.
            if alignment in (
                "BULLISH",
                "BEARISH"
            ):

                scores["TRENDING"] += 20

                evidence[
                    "TRENDING"
                ].append(
                    "Directional market structure"
                )

        # ADX is a DIRECTION-AGNOSTIC trend-strength measure. A high
        # ADX only confirms a clean directional trend when price
        # direction is also confirmed by EMA alignment. When the EMA
        # alignment is MIXED (choppy / oscillating / transitioning
        # market) a strong ADX reflects wide non-directional swings,
        # NOT a trend -- so the bonus is heavily discounted. This is
        # what lets a bounded but volatile range (high ADX, mixed EMA)
        # be classified as RANGING instead of TRENDING.
        if trend_strength == "STRONG":

            if alignment in ("BULLISH", "BEARISH"):

                scores["TRENDING"] += 30

                evidence[
                    "TRENDING"
                ].append(
                    "Strong ADX trend with directional EMA"
                )

            else:

                scores["TRENDING"] += 12

                evidence[
                    "TRENDING"
                ].append(
                    "Strong ADX but EMA alignment is mixed"
                )

        elif trend_strength == "MODERATE":

            if alignment in ("BULLISH", "BEARISH"):

                scores["TRENDING"] += 18

                evidence[
                    "TRENDING"
                ].append(
                    "Moderate ADX trend"
                )

            else:

                scores["TRENDING"] += 8

                evidence[
                    "TRENDING"
                ].append(
                    "Moderate ADX but EMA alignment is mixed"
                )

        # =====================================================
        # RANGING
        # =====================================================

        if alignment == "MIXED":

            # The slow (ema200) alignment is MIXED both in a genuine
            # range AND during a fresh reversal (ema200 lags). A real
            # range is also MIXED on the FAST EMAs; a reversal-in-
            # progress is already directional on the fast EMAs. So we
            # only credit the RANGING "mixed alignment" bonus when the
            # fast alignment is also MIXED -- this stops a genuine
            # recent reversal from being absorbed into RANGING.
            if fast_alignment == "MIXED":

                scores["RANGING"] += 25

                evidence[
                    "RANGING"
                ].append(
                    "Mixed EMA alignment"
                )

        if trend_strength == "WEAK":

            scores["RANGING"] += 35

            evidence[
                "RANGING"
            ].append(
                "Weak trend strength"
            )

        # A high ADX with a MIXED EMA alignment is a contradiction for
        # a directional trend: it means the market is swinging widely
        # but has no agreed direction. That is the signature of a
        # volatile range / consolidation, so it reinforces RANGING
        # rather than TRENDING (see TRENDING ADX discount above).
        # We suppress it when a RECENT REVERSAL is detected, because
        # there the mixed EMA is the transition itself, not a range.
        reversal_imminent = (
            reversal_info.get("transition_gap") is not None
            and reversal_info["transition_gap"] <= 90
        )

        if (
            alignment == "MIXED"
            and adx >= 40
            and not reversal_imminent
        ):

            scores["RANGING"] += 25

            evidence[
                "RANGING"
            ].append(
                "High ADX with mixed EMA = volatile range, not trend"
            )

        if volume_ratio < 1.0:

            scores["RANGING"] += 20

            evidence[
                "RANGING"
            ].append(
                "Below-average volume"
            )

        if structure == "MIXED":

            scores["RANGING"] += 20

            evidence[
                "RANGING"
            ].append(
                "Mixed market structure"
            )

        # Penalize range when volatility is extreme.

        if volatility == "EXTREME":

            scores["RANGING"] -= 20

        # =====================================================
        # BREAKOUT
        # =====================================================

        if breakout != "NONE":

            scores["BREAKOUT"] += 75

            evidence[
                "BREAKOUT"
            ].append(
                f"Confirmed {breakout}"
            )

        if volume_ratio >= 1.20:

            scores["BREAKOUT"] += 15

            evidence[
                "BREAKOUT"
            ].append(
                "Volume expansion"
            )

        if volatility in (
            "HIGH",
            "EXTREME"
        ):

            scores["BREAKOUT"] += 10

            evidence[
                "BREAKOUT"
            ].append(
                "Volatility expansion"
            )

        # =====================================================
        # HIGH VOLATILITY
        # =====================================================

        if volatility == "HIGH":

            scores[
                "HIGH_VOLATILITY"
            ] += 55

            evidence[
                "HIGH_VOLATILITY"
            ].append(
                "High ATR volatility"
            )

        elif volatility == "EXTREME":

            scores[
                "HIGH_VOLATILITY"
            ] += 80

            evidence[
                "HIGH_VOLATILITY"
            ].append(
                "Extreme ATR volatility"
            )

        if volume_ratio >= 2.0:

            scores[
                "HIGH_VOLATILITY"
            ] += 15

            evidence[
                "HIGH_VOLATILITY"
            ].append(
                "Exceptional volume"
            )

        # =====================================================
        # REVERSAL
        # =====================================================

        scores[
            "REVERSAL"
        ] += reversal_info["score"]

        evidence[
            "REVERSAL"
        ].extend(
            reversal_info["evidence"]
        )

        # =====================================================
        # CONFLICTS
        # =====================================================

        if (
            alignment == "BULLISH"
            and structure == "LH-LL"
        ):

            conflicts.append(
                "Bullish EMA alignment conflicts with bearish structure"
            )

        if (
            alignment == "BEARISH"
            and structure == "HH-HL"
        ):

            conflicts.append(
                "Bearish EMA alignment conflicts with bullish structure"
            )

        if (
            breakout != "NONE"
            and trend_strength == "WEAK"
        ):

            conflicts.append(
                "Breakout detected despite weak trend strength"
            )

        if (
            volatility == "EXTREME"
            and trend_strength == "WEAK"
            and breakout == "NONE"
        ):

            conflicts.append(
                "Extreme volatility without directional confirmation"
            )

        if (
            reversal_info["score"] >= 50
            and alignment == "MIXED"
        ):

            conflicts.append(
                "Current EMA alignment is mixed during a regime transition"
            )

        return (
            scores,
            evidence,
            conflicts
        )

    # =========================================================
    # REGIME SELECTION
    # =========================================================

    def _select_regime(
        self,
        scores,
        breakout,
        volatility,
        reversal_info
    ):

        # -----------------------------------------------------
        # 1. Confirmed breakout always wins.
        # -----------------------------------------------------

        if breakout != "NONE":

            return "BREAKOUT"

        # -----------------------------------------------------
        # 2. Strong reversal.
        #
        # A reversal wins only when (a) it is RECENT (a direction
        # flip within the last ~90 candles -- an old flip that has
        # settled into a trend is NOT a reversal any more), and
        # (b) it out-scores the current trend. Requiring recency
        # means an established new trend decays back to TRENDING.
        # -----------------------------------------------------

        reversal_recent = (
            scores["REVERSAL"] >= 60
            and reversal_info.get("transition_gap") is not None
            and reversal_info["transition_gap"] <= 90
        )

        # A confirmed recent flip must also beat the RANGING score:
        # during a transition the EMAs are often mixed, so the market
        # can look range-like. Requiring REVERSAL >= RANGING stops a
        # genuine fresh reversal from being mislabeled as a range.
        if (
            reversal_recent
            and scores["REVERSAL"]
            >= scores["TRENDING"]
            and scores["REVERSAL"]
            >= scores["RANGING"]
        ):

            return "REVERSAL"

        # -----------------------------------------------------
        # 3. Extreme volatility only wins when there is no
        #    stronger directional regime.
        # -----------------------------------------------------

        if (
            volatility == "EXTREME"
            and scores["HIGH_VOLATILITY"]
            > scores["TRENDING"] + 15
            and scores["HIGH_VOLATILITY"]
            > scores["REVERSAL"] + 15
        ):

            return "HIGH_VOLATILITY"

        # -----------------------------------------------------
        # 4. Range.
        # -----------------------------------------------------

        if (
            scores["RANGING"] >= 45
            and scores["RANGING"]
            > scores["TRENDING"]
            and scores["RANGING"]
            >= scores["REVERSAL"]
        ):

            return "RANGING"

        # -----------------------------------------------------
        # 5. Trend.
        # -----------------------------------------------------

        if scores["TRENDING"] >= 45:

            return "TRENDING"

        # -----------------------------------------------------
        # 6. High volatility fallback.
        # -----------------------------------------------------

        if scores["HIGH_VOLATILITY"] >= 50:

            return "HIGH_VOLATILITY"

        # -----------------------------------------------------
        # 7. Range fallback.
        # -----------------------------------------------------

        if scores["RANGING"] >= 40:

            return "RANGING"

        return max(
            scores,
            key=scores.get
        )

    # =========================================================
    # CONFIDENCE
    # =========================================================

    def _calculate_confidence(
        self,
        scores,
        regime
    ):

        positive = {
            key: max(
                0,
                int(value)
            )
            for key, value in scores.items()
        }

        winner = positive[
            regime
        ]

        others = sorted(
            [
                value
                for key, value
                in positive.items()
                if key != regime
            ],
            reverse=True
        )

        second = (
            others[0]
            if others
            else 0
        )

        total = sum(
            positive.values()
        )

        if total <= 0:

            return 0.0

        # -----------------------------------------------------
        # Base probability
        # -----------------------------------------------------

        base = (
            winner / total
        )

        # -----------------------------------------------------
        # Separation from second-best regime
        # -----------------------------------------------------

        separation = (
            max(
                0,
                winner - second
            )
            / max(
                winner,
                1
            )
        )

        confidence = (
            base * 0.55
            + separation * 0.45
        )

        return round(
            min(
                max(
                    confidence,
                    0.0
                ),
                0.99
            ),
            3
        )

    # =========================================================
    # PUBLIC API
    # =========================================================

    def generate_features(self):

        row = self.df.iloc[-1]

        alignment = (
            self._ema_alignment()
        )

        structure = (
            self._structure()
        )

        previous_alignment = (
            self._historical_alignment(
                20
            )
        )

        previous_structure = (
            self._previous_structure()
        )

        # Fast alignment (price vs ema20 vs ema50) is the short-horizon
        # directional read. Unlike the slow ema200 alignment it reacts within
        # ~20-50 candles, so it is the signal we use to confirm whether a
        # direction flip is RECENT (reversal) versus a stale mixed state
        # (range). A genuine reversal shows a directional fast alignment; a
        # range keeps both slow and fast alignment non-directional.
        fast_alignment = (
            self._fast_alignment_at(0)
        )

        trend_strength = (
            self._trend_strength()
        )

        volatility = (
            self._volatility()
        )

        breakout = (
            self._breakout()
        )

        reversal_info = (
            self._reversal_features()
        )

        rsi = float(
            row["rsi14"]
        )

        adx = float(
            row["adx14"]
        )

        volume_ratio = float(
            row["volume_ratio"]
        )

        atr_expansion = float(
            row["atr_expansion"]
        )

        (
            scores,
            evidence,
            conflicts
        ) = self._calculate_scores(

            alignment,

            structure,

            trend_strength,

            volatility,

            breakout,

            rsi,

            adx,

            volume_ratio,

            reversal_info,

            fast_alignment
        )

        # Prevent negative scores.

        scores = {
            key: max(
                0,
                int(value)
            )
            for key, value
            in scores.items()
        }

        regime = (
            self._select_regime(
                scores,
                breakout,
                volatility,
                reversal_info
            )
        )

        confidence = (
            self._calculate_confidence(
                scores,
                regime
            )
        )

        return {

            "engine_version": self.VERSION,

            "price": float(
                row["close"]
            ),

            "ema20": float(
                row["ema20"]
            ),

            "ema50": float(
                row["ema50"]
            ),

            "ema200": float(
                row["ema200"]
            ),

            "rsi14": round(
                rsi,
                3
            ),

            "atr14": round(
                float(row["atr14"]),
                6
            ),

            "atr_percent": round(
                float(
                    row["atr_percent"]
                ),
                6
            ),

            "atr_expansion": round(
                atr_expansion,
                3
            ),

            "adx14": round(
                adx,
                3
            ),

            "volume_ratio": round(
                volume_ratio,
                3
            ),

            "structure": structure,

            "previous_structure":
                previous_structure,

            "ema_alignment":
                alignment,

            "previous_ema_alignment":
                previous_alignment,

            "trend_strength":
                trend_strength,

            "volatility":
                volatility,

            "breakout":
                breakout,

            "regime":
                regime,

            "regime_confidence":
                confidence,

            "regime_scores": scores,

            "regime_evidence":
                evidence[regime],

            "all_regime_evidence":
                evidence,

            "reversal_analysis": {

                "score":
                    reversal_info["score"],

                "previous_alignment":
                    reversal_info[
                        "previous_alignment"
                    ],

                "current_alignment":
                    reversal_info[
                        "current_alignment"
                    ],

                "previous_structure":
                    reversal_info[
                        "previous_structure"
                    ],

                "current_structure":
                    reversal_info[
                        "current_structure"
                    ],

                "transition_gap":
                    reversal_info.get(
                        "transition_gap"
                    )

            },

            "conflicts":
                conflicts,

            "data_quality": {

                "candles":
                    len(self.df),

                "sufficient_history":
                    len(self.df) >= 200

            }

        }