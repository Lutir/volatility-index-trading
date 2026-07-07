"""Tests for core.term_structure module."""

import numpy as np
import pandas as pd
import pytest

from core.term_structure import (
    classify_term_state,
    compute_rate_of_change,
    compute_term_ratio,
    compute_term_structure,
    is_spike,
)


class TestComputeTermRatio:
    def test_basic_ratio(self):
        """VIX=15, VIX3M=20 -> ratio=0.75"""
        vix = pd.Series([15.0], name="vix")
        vix3m = pd.Series([20.0], name="vix3m")
        result = compute_term_ratio(vix, vix3m)
        assert result.name == "term_ratio"
        assert np.isclose(result.iloc[0], 0.75)

    def test_ratio_series_alignment(self):
        """Verify index alignment for multi-element series."""
        idx = pd.date_range("2024-01-01", periods=3)
        vix = pd.Series([15.0, 20.0, 25.0], index=idx)
        vix3m = pd.Series([20.0, 20.0, 20.0], index=idx)
        result = compute_term_ratio(vix, vix3m)
        expected = pd.Series([0.75, 1.0, 1.25], index=idx)
        pd.testing.assert_series_equal(result, expected, check_names=False)


class TestClassifyTermState:
    @pytest.mark.parametrize(
        "ratio_val,expected_state",
        [
            (0.84, "Deep Contango"),
            (0.85, "Normal Contango"),
            (0.99, "Normal Contango"),
            (1.0, "Backwardation"),
            (1.09, "Backwardation"),
            (1.10, "Significant Backwardation"),
            (1.19, "Significant Backwardation"),
            (1.20, "Severe Backwardation"),
            (1.50, "Severe Backwardation"),
        ],
    )
    def test_boundary_cases(self, ratio_val, expected_state):
        ratio = pd.Series([ratio_val])
        result = classify_term_state(ratio)
        assert result.name == "term_state"
        assert result.iloc[0] == expected_state


class TestComputeRateOfChange:
    def test_known_series(self):
        """Series [10,10,10,10,10,15] with period=5 -> last roc=0.5"""
        vix = pd.Series([10.0, 10.0, 10.0, 10.0, 10.0, 15.0])
        result = compute_rate_of_change(vix, periods=5)
        assert result.name == "vix_roc"
        assert np.isclose(result.iloc[5], 0.5)

    def test_first_values_are_nan(self):
        """First `periods` values should be NaN."""
        vix = pd.Series([10.0, 10.0, 10.0, 10.0, 10.0, 15.0])
        result = compute_rate_of_change(vix, periods=5)
        assert result.iloc[:5].isna().all()


class TestIsSpike:
    def test_below_threshold(self):
        """roc=0.49 with threshold=0.50 -> False"""
        roc = pd.Series([0.49])
        result = is_spike(roc, threshold=0.50)
        assert result.name == "is_spike"
        assert result.iloc[0] is np.bool_(False)

    def test_at_threshold(self):
        """roc=0.50 with threshold=0.50 -> True"""
        roc = pd.Series([0.50])
        result = is_spike(roc, threshold=0.50)
        assert result.iloc[0] is np.bool_(True)

    def test_above_threshold(self):
        """roc=0.80 with threshold=0.50 -> True"""
        roc = pd.Series([0.80])
        result = is_spike(roc, threshold=0.50)
        assert result.iloc[0] is np.bool_(True)


class TestComputeTermStructure:
    def test_returns_correct_columns(self):
        """Full orchestrator should return DataFrame with expected columns."""
        idx = pd.date_range("2024-01-01", periods=10)
        vix = pd.Series(np.linspace(12, 25, 10), index=idx)
        vix3m = pd.Series(np.full(10, 18.0), index=idx)
        result = compute_term_structure(vix, vix3m)
        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == ["term_ratio", "term_state", "vix_roc", "is_spike"]
        assert len(result) == 10

    def test_values_consistency(self):
        """Verify orchestrator output matches individual function results."""
        idx = pd.date_range("2024-01-01", periods=10)
        vix = pd.Series(np.linspace(10, 30, 10), index=idx)
        vix3m = pd.Series(np.full(10, 20.0), index=idx)
        result = compute_term_structure(vix, vix3m)

        expected_ratio = compute_term_ratio(vix, vix3m)
        pd.testing.assert_series_equal(result["term_ratio"], expected_ratio, check_names=False)
