"""Tests for core.regime module."""

import numpy as np
import pandas as pd
import pytest

from core.regime import classify_regime, compute_regime_stats


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_vix_series(values, start="2000-01-01"):
    """Create a VIX Series with a business-day index."""
    index = pd.bdate_range(start=start, periods=len(values))
    return pd.Series(values, index=index, name="vix")


# ---------------------------------------------------------------------------
# Tests for compute_regime_stats
# ---------------------------------------------------------------------------

class TestComputeRegimeStats:
    """Tests for compute_regime_stats."""

    def test_returns_correct_columns(self):
        """Output DataFrame has the expected columns."""
        vix = _make_vix_series(np.random.uniform(15, 25, size=300))
        df = compute_regime_stats(vix)
        expected_cols = {"vix", "rolling_mean", "rolling_std", "upper_1sd", "upper_2sd"}
        assert set(df.columns) == expected_cols

    def test_returns_correct_shape(self):
        """Output has same number of rows as input."""
        n = 500
        vix = _make_vix_series(np.random.uniform(15, 25, size=n))
        df = compute_regime_stats(vix)
        assert len(df) == n

    def test_first_window_rows_are_nan(self):
        """The first (window - 1) rows should have NaN rolling stats."""
        window = 240
        vix = _make_vix_series(np.random.uniform(15, 25, size=300))
        df = compute_regime_stats(vix, window=window)
        # First 239 rows should be NaN
        assert df["rolling_mean"].iloc[: window - 1].isna().all()
        assert df["rolling_std"].iloc[: window - 1].isna().all()
        # Row at index (window - 1) should be valid
        assert pd.notna(df["rolling_mean"].iloc[window - 1])

    def test_constant_vix_has_zero_std(self):
        """Constant VIX series yields std approximately zero."""
        n = 300
        vix = _make_vix_series(np.full(n, 20.0))
        df = compute_regime_stats(vix)
        # After the window is full, std should be ~0
        valid_std = df["rolling_std"].dropna()
        assert (valid_std < 1e-10).all()

    def test_upper_bands_correct(self):
        """upper_1sd and upper_2sd are computed correctly from mean and std."""
        vix = _make_vix_series(np.random.uniform(15, 25, size=300))
        df = compute_regime_stats(vix)
        valid = df.dropna()
        np.testing.assert_allclose(
            valid["upper_1sd"].values,
            valid["rolling_mean"].values + 1.0 * valid["rolling_std"].values,
        )
        np.testing.assert_allclose(
            valid["upper_2sd"].values,
            valid["rolling_mean"].values + 2.0 * valid["rolling_std"].values,
        )


# ---------------------------------------------------------------------------
# Tests for classify_regime
# ---------------------------------------------------------------------------

class TestClassifyRegime:
    """Tests for classify_regime."""

    def test_output_has_regime_and_signal_columns(self):
        """classify_regime adds regime and signal columns."""
        vix = _make_vix_series(np.random.uniform(15, 25, size=300))
        df = classify_regime(vix)
        assert "regime" in df.columns
        assert "signal" in df.columns

    def test_starts_in_risk_on(self):
        """Initial regime should be Risk-On."""
        vix = _make_vix_series(np.full(300, 20.0))
        df = classify_regime(vix)
        assert df["regime"].iloc[0] == "Risk-On"

    def test_constant_vix_spike_triggers_exit(self):
        """A sudden spike above mean+1SD in a constant series triggers EXIT.

        With constant VIX=20 for 240 days (std=0), even a small increase
        should cross above upper_1sd and trigger Risk-Off.
        """
        n = 250
        values = np.full(n, 20.0)
        # After window is established, spike VIX
        values[241] = 21.0  # Any value > 20 when std ~= 0
        vix = _make_vix_series(values)
        df = classify_regime(vix)
        # The spike day should be Risk-Off with EXIT signal
        assert df["regime"].iloc[241] == "Risk-Off"
        assert df["signal"].iloc[241] == "EXIT"

    def test_regime_transition_to_risk_off_and_back_via_capitulation(self):
        """Full cycle: Risk-On -> Risk-Off (EXIT) -> Risk-On (BUY_THE_DIP).

        Uses a series with meaningful variance so that the 1SD and 2SD
        bands are wide enough to allow values between them.
        With mean=20, std=5: upper_1sd=25, upper_2sd=30.
        """
        # Build 240-day base with mean~20 and std~5 using a repeating pattern
        rng = np.random.default_rng(42)
        base = rng.normal(loc=20.0, scale=5.0, size=240)
        base = np.clip(base, 10.0, 35.0)  # Keep realistic

        # Compute expected stats from base to calibrate spikes
        base_mean = base.mean()
        base_std = base.std(ddof=1)

        # Day 240: spike clearly above mean+1*std but below mean+2*std -> EXIT
        spike_1sd_val = base_mean + 1.5 * base_std
        spike_1sd = np.array([spike_1sd_val])

        # Days 241-244: stay between upper_1sd and upper_2sd (Risk-Off persists)
        elevated_val = base_mean + 1.2 * base_std
        elevated = np.full(4, elevated_val)

        # Day 245: massive spike above mean+2*std -> BUY_THE_DIP
        spike_2sd_val = base_mean + 2.5 * base_std
        spike_2sd = np.array([spike_2sd_val])

        # Day 246+: back to normal
        tail = np.full(10, base_mean)

        values = np.concatenate([base, spike_1sd, elevated, spike_2sd, tail])
        vix = _make_vix_series(values)
        df = classify_regime(vix)

        # Day 240: should be EXIT / Risk-Off
        assert df["regime"].iloc[240] == "Risk-Off"
        assert df["signal"].iloc[240] == "EXIT"

        # Days 241-244: should remain Risk-Off (between bands, above mean)
        for i in range(241, 245):
            assert df["regime"].iloc[i] == "Risk-Off", (
                f"Day {i}: expected Risk-Off, got {df['regime'].iloc[i]}. "
                f"VIX={df['vix'].iloc[i]:.2f}, mean={df['rolling_mean'].iloc[i]:.2f}, "
                f"upper_2sd={df['upper_2sd'].iloc[i]:.2f}"
            )

        # Day 245: capitulation spike -> BUY_THE_DIP / Risk-On
        assert df["regime"].iloc[245] == "Risk-On"
        assert df["signal"].iloc[245] == "BUY_THE_DIP"

    def test_regime_transition_back_via_mean_reversion(self):
        """Risk-Off -> Risk-On when VIX drops below rolling mean.

        After entering Risk-Off, if VIX drops below the rolling mean
        the regime should revert to Risk-On.
        """
        # 240 days at VIX=20, then spike, then drop below mean
        base = np.full(240, 20.0)
        # Day 240: spike -> EXIT
        spike = np.array([25.0])
        # Day 241: drop well below mean (mean is ~20 due to base period)
        drop = np.array([15.0])
        tail = np.full(10, 18.0)

        values = np.concatenate([base, spike, drop, tail])
        vix = _make_vix_series(values)
        df = classify_regime(vix)

        # Day 240: EXIT
        assert df["regime"].iloc[240] == "Risk-Off"
        assert df["signal"].iloc[240] == "EXIT"

        # Day 241: VIX=15 < rolling_mean (~20) -> back to Risk-On
        assert df["regime"].iloc[241] == "Risk-On"

    def test_regime_persists_without_trigger(self):
        """Regime should not change without a transition condition."""
        # Stable VIX that stays well within bands
        vix = _make_vix_series(np.full(300, 20.0))
        df = classify_regime(vix)
        # All should be Risk-On with HOLD signal
        assert (df["regime"] == "Risk-On").all()
        assert (df["signal"] == "HOLD").all()

    def test_first_240_rows_have_nan_stats(self):
        """First 240 rows have NaN stats but still get a regime assignment."""
        vix = _make_vix_series(np.random.uniform(15, 25, size=300))
        df = classify_regime(vix)
        # Stats are NaN for first 239 rows
        assert df["rolling_mean"].iloc[:239].isna().all()
        # But regime is still assigned (defaults to Risk-On)
        assert (df["regime"].iloc[:239] == "Risk-On").all()
