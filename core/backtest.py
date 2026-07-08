"""Vectorized backtesting engine for VIX-based timing signals applied to SPY returns."""

import numpy as np
import pandas as pd

from config.constants import TRANSACTION_COST


# ---------------------------------------------------------------------------
# Signal-to-weight mapping
# ---------------------------------------------------------------------------

_SIGNAL_WEIGHTS = {
    "INVEST": 1.0,
    "BUY_THE_DIP": 1.0,
    "CAUTION": 0.5,
    "EXIT": 0.0,
}


# ---------------------------------------------------------------------------
# Core backtest
# ---------------------------------------------------------------------------

def backtest_strategy(
    spy_returns: pd.Series,
    signals: pd.Series,
    transaction_cost: float = TRANSACTION_COST,
) -> pd.DataFrame:
    """Run a vectorized backtest applying VIX timing signals to SPY returns.

    Parameters
    ----------
    spy_returns : pd.Series
        Daily SPY returns (pct_change style, e.g. 0.01 = +1%).
    signals : pd.Series
        Signal labels with the same index as spy_returns.
        Valid values: "INVEST", "CAUTION", "EXIT", "BUY_THE_DIP".
    transaction_cost : float
        One-way transaction cost applied on each weight change.

    Returns
    -------
    pd.DataFrame
        Columns: spy_return, signal, weight, strategy_return,
                 strategy_equity, benchmark_equity.
    """
    if spy_returns.empty:
        return pd.DataFrame(
            columns=[
                "spy_return", "signal", "weight",
                "strategy_return", "strategy_equity", "benchmark_equity",
            ]
        )

    df = pd.DataFrame({"spy_return": spy_returns, "signal": signals})
    df["weight"] = df["signal"].map(_SIGNAL_WEIGHTS).fillna(0.0)

    # Detect weight changes and apply transaction cost
    weight_change = df["weight"].diff().abs()
    # First row: treat going from 0 (cash) to whatever the first weight is as a change
    weight_change.iloc[0] = abs(df["weight"].iloc[0])

    # Transaction cost is proportional to the absolute weight change
    cost = weight_change * transaction_cost

    # Strategy return = weighted spy return minus transaction costs
    df["strategy_return"] = df["weight"] * df["spy_return"] - cost

    # Compute equity curves (both start at 1.0)
    df["strategy_equity"] = (1 + df["strategy_return"]).cumprod()
    df["benchmark_equity"] = (1 + df["spy_return"]).cumprod()

    return df


# ---------------------------------------------------------------------------
# Performance metrics
# ---------------------------------------------------------------------------

def compute_metrics(equity_curve: pd.Series, weights: pd.Series | None = None) -> dict:
    """Compute performance metrics from an equity curve.

    Parameters
    ----------
    equity_curve : pd.Series
        Equity curve starting at 1.0.
    weights : pd.Series, optional
        Position weights for computing time-in-market.

    Returns
    -------
    dict
        Keys: total_return, annualized_return, sharpe_ratio,
              max_drawdown, calmar_ratio, time_in_market.
    """
    if equity_curve.empty or len(equity_curve) < 2:
        return {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown": 0.0,
            "calmar_ratio": 0.0,
            "time_in_market": 0.0,
        }

    initial = equity_curve.iloc[0]
    final = equity_curve.iloc[-1]
    n = len(equity_curve)

    # Total return
    total_return = final / initial - 1.0

    # Annualized return (assume 252 trading days per year)
    annualized_return = (final / initial) ** (252 / n) - 1.0

    # Daily returns from equity curve
    daily_returns = equity_curve.pct_change().dropna()

    # Sharpe ratio (annualized, 0 risk-free rate)
    if daily_returns.std() == 0 or np.isnan(daily_returns.std()):
        sharpe_ratio = 0.0
    else:
        sharpe_ratio = (daily_returns.mean() / daily_returns.std()) * np.sqrt(252)

    # Maximum drawdown
    running_max = equity_curve.cummax()
    drawdown = (equity_curve - running_max) / running_max
    max_drawdown = drawdown.min()  # Will be negative or zero

    # Calmar ratio
    if max_drawdown == 0:
        calmar_ratio = float("inf") if annualized_return > 0 else 0.0
    else:
        calmar_ratio = annualized_return / abs(max_drawdown)

    # Time in market
    if weights is not None and not weights.empty:
        time_in_market = (weights > 0).mean()
    else:
        time_in_market = 1.0

    return {
        "total_return": total_return,
        "annualized_return": annualized_return,
        "sharpe_ratio": sharpe_ratio,
        "max_drawdown": max_drawdown,
        "calmar_ratio": calmar_ratio,
        "time_in_market": time_in_market,
    }


# ---------------------------------------------------------------------------
# Strategy comparison
# ---------------------------------------------------------------------------

def compare_strategies(
    spy_returns: pd.Series,
    signals: pd.Series,
    transaction_cost: float = TRANSACTION_COST,
) -> dict:
    """Run backtest and compare strategy vs. buy-and-hold benchmark.

    Parameters
    ----------
    spy_returns : pd.Series
        Daily SPY returns.
    signals : pd.Series
        Signal labels (same index as spy_returns).
    transaction_cost : float
        Round-trip transaction cost.

    Returns
    -------
    dict
        Keys: "strategy" (metrics dict), "benchmark" (metrics dict),
              "backtest_df" (full backtest DataFrame).
    """
    df = backtest_strategy(spy_returns, signals, transaction_cost)

    if df.empty:
        empty_metrics = compute_metrics(pd.Series(dtype=float))
        return {
            "strategy": empty_metrics,
            "benchmark": empty_metrics,
            "backtest_df": df,
        }

    strategy_metrics = compute_metrics(df["strategy_equity"], weights=df["weight"])
    benchmark_metrics = compute_metrics(df["benchmark_equity"])

    return {
        "strategy": strategy_metrics,
        "benchmark": benchmark_metrics,
        "backtest_df": df,
    }
