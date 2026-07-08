"""Tests for core.backtest module."""

import numpy as np
import pandas as pd
import pytest

from core.backtest import backtest_strategy, compute_metrics, compare_strategies
from config.constants import TRANSACTION_COST


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_returns(values, start="2020-01-02"):
    """Create a daily returns Series with a business-day index."""
    index = pd.bdate_range(start=start, periods=len(values))
    return pd.Series(values, index=index, name="spy_return")


def _make_signals(values, start="2020-01-02"):
    """Create a signals Series with a business-day index."""
    index = pd.bdate_range(start=start, periods=len(values))
    return pd.Series(values, index=index, name="signal")


# ---------------------------------------------------------------------------
# Tests for backtest_strategy
# ---------------------------------------------------------------------------

class TestBacktestStrategy:
    """Tests for backtest_strategy."""

    def test_invest_signal_matches_benchmark(self):
        """Constant INVEST signal produces returns identical to benchmark minus initial cost.

        With constant INVEST, weight is always 1.0. The only transaction cost
        is on day 0 (going from 0 to 1.0 weight). After that, strategy_return
        equals spy_return exactly.
        """
        n = 50
        rng = np.random.default_rng(42)
        returns = rng.normal(0.001, 0.01, size=n)
        spy_ret = _make_returns(returns)
        signals = _make_signals(["INVEST"] * n)

        df = backtest_strategy(spy_ret, signals)

        # After day 0, strategy return should equal spy return (no more costs)
        np.testing.assert_allclose(
            df["strategy_return"].iloc[1:].values,
            df["spy_return"].iloc[1:].values,
            atol=1e-12,
        )

        # Day 0: strategy return = spy_return - transaction_cost (weight goes 0->1)
        expected_day0 = returns[0] - TRANSACTION_COST
        assert abs(df["strategy_return"].iloc[0] - expected_day0) < 1e-12

    def test_exit_signal_flat_equity(self):
        """Constant EXIT signal produces a flat (slightly declining) equity curve.

        With EXIT, weight=0. Only transaction cost on day 0 if going from
        weight 0 to 0 (no change), so actually zero cost as well.
        """
        n = 50
        rng = np.random.default_rng(42)
        returns = rng.normal(0.001, 0.01, size=n)
        spy_ret = _make_returns(returns)
        signals = _make_signals(["EXIT"] * n)

        df = backtest_strategy(spy_ret, signals)

        # Weight is 0 everywhere, initial weight change is abs(0 - 0) = 0
        assert (df["weight"] == 0.0).all()

        # Strategy return is 0 on all days (no position, no cost)
        np.testing.assert_allclose(
            df["strategy_return"].values,
            np.zeros(n),
            atol=1e-12,
        )

        # Equity stays at 1.0
        np.testing.assert_allclose(
            df["strategy_equity"].values,
            np.ones(n),
            atol=1e-12,
        )

    def test_caution_captures_half_returns(self):
        """CAUTION signal captures 50% of SPY returns (after initial cost)."""
        n = 50
        rng = np.random.default_rng(42)
        returns = rng.normal(0.001, 0.01, size=n)
        spy_ret = _make_returns(returns)
        signals = _make_signals(["CAUTION"] * n)

        df = backtest_strategy(spy_ret, signals)

        # After day 0, strategy return = 0.5 * spy_return
        np.testing.assert_allclose(
            df["strategy_return"].iloc[1:].values,
            0.5 * df["spy_return"].iloc[1:].values,
            atol=1e-12,
        )

        # Day 0: weight goes from 0 to 0.5, cost = 0.5 * TRANSACTION_COST
        expected_day0 = 0.5 * returns[0] - 0.5 * TRANSACTION_COST
        assert abs(df["strategy_return"].iloc[0] - expected_day0) < 1e-12

    def test_transaction_costs_on_weight_changes(self):
        """Transaction costs are applied when weight changes between days."""
        # Scenario: INVEST -> EXIT -> INVEST (two weight changes after day 0)
        returns = [0.01, 0.02, -0.01, 0.015, 0.005]
        signals = ["INVEST", "INVEST", "EXIT", "EXIT", "INVEST"]
        spy_ret = _make_returns(returns)
        sig = _make_signals(signals)

        df = backtest_strategy(spy_ret, sig, transaction_cost=TRANSACTION_COST)

        # Day 0: INVEST, weight 1.0, change from 0 = 1.0
        #   return = 1.0 * 0.01 - 1.0 * 0.0005 = 0.0095
        expected_0 = 1.0 * 0.01 - 1.0 * TRANSACTION_COST
        assert abs(df["strategy_return"].iloc[0] - expected_0) < 1e-12

        # Day 1: INVEST, weight 1.0, no change
        #   return = 1.0 * 0.02 - 0 = 0.02
        expected_1 = 1.0 * 0.02
        assert abs(df["strategy_return"].iloc[1] - expected_1) < 1e-12

        # Day 2: EXIT, weight 0.0, change = |0-1| = 1.0
        #   return = 0.0 * (-0.01) - 1.0 * 0.0005 = -0.0005
        expected_2 = 0.0 * (-0.01) - 1.0 * TRANSACTION_COST
        assert abs(df["strategy_return"].iloc[2] - expected_2) < 1e-12

        # Day 3: EXIT, weight 0.0, no change
        #   return = 0.0 * 0.015 - 0 = 0.0
        expected_3 = 0.0
        assert abs(df["strategy_return"].iloc[3] - expected_3) < 1e-12

        # Day 4: INVEST, weight 1.0, change = |1-0| = 1.0
        #   return = 1.0 * 0.005 - 1.0 * 0.0005 = 0.0045
        expected_4 = 1.0 * 0.005 - 1.0 * TRANSACTION_COST
        assert abs(df["strategy_return"].iloc[4] - expected_4) < 1e-12

    def test_output_columns(self):
        """Backtest output has all expected columns."""
        spy_ret = _make_returns([0.01, 0.02, -0.01])
        signals = _make_signals(["INVEST", "CAUTION", "EXIT"])

        df = backtest_strategy(spy_ret, signals)

        expected_cols = {
            "spy_return", "signal", "weight",
            "strategy_return", "strategy_equity", "benchmark_equity",
        }
        assert set(df.columns) == expected_cols

    def test_equity_curves_start_from_one(self):
        """Both equity curves compound from an initial value near 1.0."""
        spy_ret = _make_returns([0.01, 0.02, -0.01, 0.005])
        signals = _make_signals(["INVEST", "INVEST", "INVEST", "INVEST"])

        df = backtest_strategy(spy_ret, signals)

        # Benchmark equity: (1+0.01) * (1+0.02) * (1-0.01) * (1+0.005)
        expected_bench = np.cumprod(1 + np.array([0.01, 0.02, -0.01, 0.005]))
        np.testing.assert_allclose(
            df["benchmark_equity"].values,
            expected_bench,
            atol=1e-10,
        )

    def test_buy_the_dip_same_as_invest(self):
        """BUY_THE_DIP has the same weight (1.0) as INVEST."""
        spy_ret = _make_returns([0.01, 0.02, -0.01])
        signals_invest = _make_signals(["INVEST", "INVEST", "INVEST"])
        signals_btd = _make_signals(["BUY_THE_DIP", "BUY_THE_DIP", "BUY_THE_DIP"])

        df_invest = backtest_strategy(spy_ret, signals_invest)
        df_btd = backtest_strategy(spy_ret, signals_btd)

        np.testing.assert_allclose(
            df_invest["strategy_return"].values,
            df_btd["strategy_return"].values,
            atol=1e-12,
        )


# ---------------------------------------------------------------------------
# Tests for compute_metrics
# ---------------------------------------------------------------------------

class TestComputeMetrics:
    """Tests for compute_metrics."""

    def test_known_equity_curve(self):
        """Verify metrics with a known equity curve: [1.0, 1.1, 1.05, 1.2]."""
        equity = pd.Series([1.0, 1.1, 1.05, 1.2])
        metrics = compute_metrics(equity)

        # Total return: 1.2/1.0 - 1 = 0.2
        assert abs(metrics["total_return"] - 0.2) < 1e-10

        # Annualized return: (1.2)^(252/4) - 1
        expected_ann = (1.2) ** (252 / 4) - 1.0
        assert abs(metrics["annualized_return"] - expected_ann) < 1e-10

        # Max drawdown: peak was 1.1, trough was 1.05 -> (1.05-1.1)/1.1
        expected_dd = (1.05 - 1.1) / 1.1
        assert abs(metrics["max_drawdown"] - expected_dd) < 1e-10

        # Calmar ratio: annualized_return / abs(max_drawdown)
        expected_calmar = expected_ann / abs(expected_dd)
        assert abs(metrics["calmar_ratio"] - expected_calmar) < 1e-6

    def test_flat_equity_zero_sharpe(self):
        """Flat equity curve has zero Sharpe ratio (zero std)."""
        equity = pd.Series([1.0, 1.0, 1.0, 1.0, 1.0])
        metrics = compute_metrics(equity)

        assert metrics["sharpe_ratio"] == 0.0
        assert metrics["total_return"] == 0.0
        assert metrics["max_drawdown"] == 0.0

    def test_monotonically_increasing_no_drawdown(self):
        """Monotonically increasing equity has zero drawdown."""
        equity = pd.Series([1.0, 1.01, 1.02, 1.03, 1.04])
        metrics = compute_metrics(equity)

        assert metrics["max_drawdown"] == 0.0
        assert metrics["calmar_ratio"] == float("inf")

    def test_time_in_market_with_weights(self):
        """time_in_market reflects fraction of days with weight > 0."""
        equity = pd.Series([1.0, 1.01, 1.01, 1.02, 1.02])
        weights = pd.Series([1.0, 1.0, 0.0, 0.0, 1.0])
        metrics = compute_metrics(equity, weights=weights)

        # 3 out of 5 days have weight > 0
        assert abs(metrics["time_in_market"] - 0.6) < 1e-10

    def test_empty_series(self):
        """Empty equity curve returns zero metrics without crashing."""
        equity = pd.Series(dtype=float)
        metrics = compute_metrics(equity)

        assert metrics["total_return"] == 0.0
        assert metrics["annualized_return"] == 0.0
        assert metrics["sharpe_ratio"] == 0.0
        assert metrics["max_drawdown"] == 0.0

    def test_single_element(self):
        """Single-element equity curve returns zero metrics."""
        equity = pd.Series([1.0])
        metrics = compute_metrics(equity)

        assert metrics["total_return"] == 0.0


# ---------------------------------------------------------------------------
# Tests for compare_strategies
# ---------------------------------------------------------------------------

class TestCompareStrategies:
    """Tests for compare_strategies."""

    def test_returns_expected_structure(self):
        """compare_strategies returns dict with strategy, benchmark, backtest_df."""
        n = 30
        rng = np.random.default_rng(99)
        spy_ret = _make_returns(rng.normal(0.001, 0.01, size=n))
        signals = _make_signals(["INVEST"] * 15 + ["EXIT"] * 15)

        result = compare_strategies(spy_ret, signals)

        assert "strategy" in result
        assert "benchmark" in result
        assert "backtest_df" in result

        # Metrics dicts have expected keys
        expected_keys = {
            "total_return", "annualized_return", "sharpe_ratio",
            "max_drawdown", "calmar_ratio", "time_in_market",
        }
        assert set(result["strategy"].keys()) == expected_keys
        assert set(result["benchmark"].keys()) == expected_keys

        # backtest_df is a DataFrame
        assert isinstance(result["backtest_df"], pd.DataFrame)

    def test_benchmark_time_in_market_is_one(self):
        """Benchmark is always fully invested (time_in_market = 1.0)."""
        spy_ret = _make_returns([0.01, 0.02, -0.01, 0.005])
        signals = _make_signals(["INVEST", "EXIT", "CAUTION", "INVEST"])

        result = compare_strategies(spy_ret, signals)

        assert result["benchmark"]["time_in_market"] == 1.0

    def test_strategy_time_in_market_reflects_exits(self):
        """Strategy time_in_market < 1.0 when EXIT signals are present."""
        spy_ret = _make_returns([0.01, 0.02, -0.01, 0.005])
        signals = _make_signals(["INVEST", "EXIT", "EXIT", "INVEST"])

        result = compare_strategies(spy_ret, signals)

        # 2 out of 4 days are EXIT (weight=0), so time_in_market = 0.5
        assert abs(result["strategy"]["time_in_market"] - 0.5) < 1e-10

    def test_empty_inputs(self):
        """Empty inputs don't crash and return zero metrics."""
        spy_ret = pd.Series(dtype=float)
        signals = pd.Series(dtype=object)

        result = compare_strategies(spy_ret, signals)

        assert result["strategy"]["total_return"] == 0.0
        assert result["benchmark"]["total_return"] == 0.0
        assert result["backtest_df"].empty
