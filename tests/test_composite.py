"""Tests for the composite signal module."""

import numpy as np
import pandas as pd
import pytest

from core.composite import compute_composite, _decision_matrix, _classify_vix_level, get_current_signal


@pytest.fixture
def sample_data():
    """Create 300 days of synthetic VIX and VIX3M data."""
    np.random.seed(42)
    dates = pd.date_range("2020-01-01", periods=300, freq="B")
    vix = pd.Series(18 + np.random.randn(300).cumsum() * 0.5, index=dates, name="vix")
    vix = vix.clip(lower=9)
    vix3m = vix * 1.1  # contango by default
    vix3m.name = "vix3m"
    return vix, vix3m


class TestClassifyVixLevel:
    def test_low(self):
        s = pd.Series([12.0])
        assert _classify_vix_level(s).iloc[0] == "low"

    def test_normal(self):
        s = pd.Series([17.0])
        assert _classify_vix_level(s).iloc[0] == "normal"

    def test_elevated(self):
        s = pd.Series([25.0])
        assert _classify_vix_level(s).iloc[0] == "elevated"

    def test_high(self):
        s = pd.Series([35.0])
        assert _classify_vix_level(s).iloc[0] == "high"

    def test_extreme(self):
        s = pd.Series([50.0])
        assert _classify_vix_level(s).iloc[0] == "extreme"


class TestDecisionMatrix:
    def test_buy_the_dip_on_spike(self):
        row = pd.Series({
            "vix_level": "extreme",
            "regime": "Risk-Off",
            "regime_signal": "HOLD",
            "term_ratio": 1.3,
            "is_spike": True,
        })
        assert _decision_matrix(row) == "BUY_THE_DIP"

    def test_exit_on_regime_signal(self):
        row = pd.Series({
            "vix_level": "elevated",
            "regime": "Risk-Off",
            "regime_signal": "EXIT",
            "term_ratio": 0.95,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "EXIT"

    def test_exit_on_risk_off_regime(self):
        row = pd.Series({
            "vix_level": "normal",
            "regime": "Risk-Off",
            "regime_signal": "HOLD",
            "term_ratio": 0.95,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "EXIT"

    def test_caution_on_elevated_contango(self):
        row = pd.Series({
            "vix_level": "elevated",
            "regime": "Risk-On",
            "regime_signal": "HOLD",
            "term_ratio": 0.92,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "CAUTION"

    def test_exit_on_elevated_backwardation(self):
        row = pd.Series({
            "vix_level": "elevated",
            "regime": "Risk-On",
            "regime_signal": "HOLD",
            "term_ratio": 1.05,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "EXIT"

    def test_caution_on_deep_contango(self):
        row = pd.Series({
            "vix_level": "normal",
            "regime": "Risk-On",
            "regime_signal": "HOLD",
            "term_ratio": 0.80,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "CAUTION"

    def test_invest_normal_conditions(self):
        row = pd.Series({
            "vix_level": "normal",
            "regime": "Risk-On",
            "regime_signal": "HOLD",
            "term_ratio": 0.92,
            "is_spike": False,
        })
        assert _decision_matrix(row) == "INVEST"


class TestComputeComposite:
    def test_output_columns(self, sample_data):
        vix, vix3m = sample_data
        df = compute_composite(vix, vix3m)
        expected_cols = {
            "vix", "rolling_mean", "upper_1sd", "upper_2sd",
            "regime", "regime_signal", "term_ratio", "term_state",
            "vix_roc", "is_spike", "vix_level", "composite_signal", "rationale",
        }
        assert expected_cols.issubset(set(df.columns))

    def test_signals_are_valid(self, sample_data):
        vix, vix3m = sample_data
        df = compute_composite(vix, vix3m)
        valid = {"INVEST", "CAUTION", "EXIT", "BUY_THE_DIP"}
        assert set(df["composite_signal"].unique()).issubset(valid)

    def test_rationale_not_empty(self, sample_data):
        vix, vix3m = sample_data
        df = compute_composite(vix, vix3m)
        assert all(len(r) > 0 for r in df["rationale"])


class TestGetCurrentSignal:
    def test_returns_dict_with_required_keys(self, sample_data):
        vix, vix3m = sample_data
        result = get_current_signal(vix, vix3m)
        required_keys = {"date", "vix", "signal", "regime", "term_state", "term_ratio", "vix_roc", "rationale"}
        assert required_keys.issubset(set(result.keys()))

    def test_signal_is_valid(self, sample_data):
        vix, vix3m = sample_data
        result = get_current_signal(vix, vix3m)
        assert result["signal"] in {"INVEST", "CAUTION", "EXIT", "BUY_THE_DIP"}
