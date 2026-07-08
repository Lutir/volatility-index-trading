"""Strategy Backtest — compare VIX timing strategy vs buy-and-hold SPY."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date, datetime

st.set_page_config(page_title="Backtest", page_icon="\U0001f4ca")

from core.data import fetch_vix, fetch_vix3m, fetch_spy, fetch_all
from core.composite import compute_composite
from core.backtest import backtest_strategy, compute_metrics, compare_strategies
from config.constants import DATA_START_VIX3M, DATA_START_COMPOSITE, TRANSACTION_COST, CACHE_TTL_BACKTEST


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------

st.sidebar.header("Backtest Parameters")

start_date = st.sidebar.date_input(
    "Start Date",
    value=datetime(2007, 1, 1),
    min_value=datetime(2007, 1, 1),
    help="VIX3M data available from 2007-01-01",
)

end_date = st.sidebar.date_input(
    "End Date",
    value=date.today(),
)

transaction_cost_pct = st.sidebar.slider(
    "Transaction Cost (%)",
    min_value=0.0,
    max_value=0.5,
    value=0.05,
    step=0.01,
    format="%.2f%%",
    help="Round-trip cost applied on each weight change",
)
transaction_cost = transaction_cost_pct / 100.0


# ---------------------------------------------------------------------------
# Data Loading & Computation
# ---------------------------------------------------------------------------

st.title("Strategy Backtest")


@st.cache_data(ttl=CACHE_TTL_BACKTEST)
def run_backtest(start: str, end: str, tx_cost: float) -> dict:
    """Fetch data, compute composite signals, and run backtest."""
    data = fetch_all(start=start, end=end)
    if data.empty:
        return None

    composite = compute_composite(data["vix"], data["vix3m"])
    signals = composite["composite_signal"]

    # Align signals with SPY returns
    spy_returns = data["spy_return"].loc[signals.index]
    common_idx = spy_returns.index.intersection(signals.index)
    spy_returns = spy_returns.loc[common_idx].dropna()
    signals = signals.loc[common_idx].loc[spy_returns.index]

    result = compare_strategies(spy_returns, signals, transaction_cost=tx_cost)
    result["signals_series"] = signals
    return result


with st.spinner("Running backtest..."):
    result = run_backtest(
        start=str(start_date),
        end=str(end_date),
        tx_cost=transaction_cost,
    )

if result is None or result["backtest_df"].empty:
    st.error("No data available for the selected date range. Try a wider range.")
    st.stop()

strategy_metrics = result["strategy"]
benchmark_metrics = result["benchmark"]
bt_df = result["backtest_df"]
signals_series = result["signals_series"]


# ---------------------------------------------------------------------------
# Performance Metrics
# ---------------------------------------------------------------------------

st.subheader("Performance Metrics")

col_strat, col_bench = st.columns(2)

with col_strat:
    st.markdown("**VIX Strategy**")
    delta_ret = strategy_metrics["annualized_return"] - benchmark_metrics["annualized_return"]
    st.metric(
        "Annualized Return",
        f"{strategy_metrics['annualized_return']:.2%}",
        delta=f"{delta_ret:+.2%}",
    )

    delta_sharpe = strategy_metrics["sharpe_ratio"] - benchmark_metrics["sharpe_ratio"]
    st.metric(
        "Sharpe Ratio",
        f"{strategy_metrics['sharpe_ratio']:.2f}",
        delta=f"{delta_sharpe:+.2f}",
    )

    # For max drawdown, less negative is better so we flip the delta sign logic
    delta_dd = strategy_metrics["max_drawdown"] - benchmark_metrics["max_drawdown"]
    st.metric(
        "Max Drawdown",
        f"{strategy_metrics['max_drawdown']:.2%}",
        delta=f"{delta_dd:+.2%}",
        delta_color="inverse",
    )

    delta_calmar = strategy_metrics["calmar_ratio"] - benchmark_metrics["calmar_ratio"]
    st.metric(
        "Calmar Ratio",
        f"{strategy_metrics['calmar_ratio']:.2f}",
        delta=f"{delta_calmar:+.2f}",
    )

    st.metric(
        "Time in Market",
        f"{strategy_metrics['time_in_market']:.1%}",
    )

with col_bench:
    st.markdown("**Buy & Hold (SPY)**")
    st.metric(
        "Annualized Return",
        f"{benchmark_metrics['annualized_return']:.2%}",
    )
    st.metric(
        "Sharpe Ratio",
        f"{benchmark_metrics['sharpe_ratio']:.2f}",
    )
    st.metric(
        "Max Drawdown",
        f"{benchmark_metrics['max_drawdown']:.2%}",
    )
    st.metric(
        "Calmar Ratio",
        f"{benchmark_metrics['calmar_ratio']:.2f}",
    )
    st.metric(
        "Time in Market",
        f"{benchmark_metrics['time_in_market']:.1%}",
    )


# ---------------------------------------------------------------------------
# Chart 1: Equity Curves
# ---------------------------------------------------------------------------

st.subheader("Equity Curves ($10,000 Initial Investment)")

INITIAL_INVESTMENT = 10_000

fig_equity = go.Figure()

fig_equity.add_trace(go.Scatter(
    x=bt_df.index,
    y=bt_df["strategy_equity"] * INITIAL_INVESTMENT,
    name="VIX Strategy",
    line=dict(color="#1f77b4", width=2),
))

fig_equity.add_trace(go.Scatter(
    x=bt_df.index,
    y=bt_df["benchmark_equity"] * INITIAL_INVESTMENT,
    name="Buy & Hold (SPY)",
    line=dict(color="#7f7f7f", width=2),
))

# Annotate key events
annotations = []
events = {
    "GFC 2008": pd.Timestamp("2008-09-15"),
    "COVID 2020": pd.Timestamp("2020-03-16"),
}
for label, evt_date in events.items():
    if evt_date in bt_df.index or (bt_df.index.min() <= evt_date <= bt_df.index.max()):
        # Find nearest date in index
        nearest_idx = bt_df.index.get_indexer([evt_date], method="nearest")[0]
        nearest_date = bt_df.index[nearest_idx]
        y_val = bt_df.loc[nearest_date, "strategy_equity"] * INITIAL_INVESTMENT
        annotations.append(dict(
            x=nearest_date,
            y=y_val,
            xref="x",
            yref="y",
            text=label,
            showarrow=True,
            arrowhead=2,
            arrowsize=1,
            arrowwidth=1,
            ax=0,
            ay=-40,
            font=dict(size=11),
        ))

fig_equity.update_layout(
    yaxis_type="log",
    yaxis_title="Portfolio Value ($)",
    xaxis_title="Date",
    hovermode="x unified",
    legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01),
    annotations=annotations,
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=60, r=20, t=30, b=40),
)
fig_equity.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.2)")
fig_equity.update_yaxes(showgrid=True, gridcolor="rgba(128,128,128,0.2)")

st.plotly_chart(fig_equity, use_container_width=True)


# ---------------------------------------------------------------------------
# Chart 2: Drawdown
# ---------------------------------------------------------------------------

st.subheader("Drawdown")

# Compute drawdowns
strat_running_max = bt_df["strategy_equity"].cummax()
strat_drawdown = (bt_df["strategy_equity"] - strat_running_max) / strat_running_max

bench_running_max = bt_df["benchmark_equity"].cummax()
bench_drawdown = (bt_df["benchmark_equity"] - bench_running_max) / bench_running_max

fig_dd = go.Figure()

fig_dd.add_trace(go.Scatter(
    x=bt_df.index,
    y=bench_drawdown * 100,
    name="Buy & Hold (SPY)",
    fill="tozeroy",
    line=dict(color="rgba(127,127,127,0.6)", width=1),
    fillcolor="rgba(127,127,127,0.2)",
))

fig_dd.add_trace(go.Scatter(
    x=bt_df.index,
    y=strat_drawdown * 100,
    name="VIX Strategy",
    fill="tozeroy",
    line=dict(color="#1f77b4", width=1.5),
    fillcolor="rgba(31,119,180,0.3)",
))

fig_dd.update_layout(
    yaxis_title="Drawdown (%)",
    xaxis_title="Date",
    hovermode="x unified",
    legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01),
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=60, r=20, t=30, b=40),
)
fig_dd.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.2)")
fig_dd.update_yaxes(showgrid=True, gridcolor="rgba(128,128,128,0.2)")

st.plotly_chart(fig_dd, use_container_width=True)


# ---------------------------------------------------------------------------
# Chart 3: Signal Distribution
# ---------------------------------------------------------------------------

st.subheader("Signal Distribution")

signal_counts = signals_series.value_counts()
signal_order = ["INVEST", "CAUTION", "EXIT", "BUY_THE_DIP"]
signal_counts = signal_counts.reindex(signal_order).fillna(0)
signal_pcts = signal_counts / signal_counts.sum() * 100

signal_colors = {
    "INVEST": "#2ca02c",
    "CAUTION": "#ff7f0e",
    "EXIT": "#d62728",
    "BUY_THE_DIP": "#1f77b4",
}

fig_signals = go.Figure(data=[go.Pie(
    labels=signal_counts.index.tolist(),
    values=signal_counts.values.tolist(),
    marker=dict(colors=[signal_colors.get(s, "#999999") for s in signal_counts.index]),
    textinfo="label+percent",
    hovertemplate="%{label}: %{value} days (%{percent})<extra></extra>",
)])

fig_signals.update_layout(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=20, r=20, t=30, b=20),
)

st.plotly_chart(fig_signals, use_container_width=True)


# ---------------------------------------------------------------------------
# Trade Log (Expandable)
# ---------------------------------------------------------------------------

st.subheader("Trade Log")

with st.expander("Show regime transitions"):
    # Build transition log: only show rows where signal changes
    signal_df = pd.DataFrame({"signal": signals_series})
    signal_df["prev_signal"] = signal_df["signal"].shift(1)
    transitions = signal_df[signal_df["signal"] != signal_df["prev_signal"]].copy()
    transitions = transitions.iloc[1:]  # Drop the first row (no prior signal)

    if transitions.empty:
        st.info("No regime transitions in the selected period.")
    else:
        trade_log = pd.DataFrame({
            "Date": transitions.index.strftime("%Y-%m-%d"),
            "From Signal": transitions["prev_signal"].values,
            "To Signal": transitions["signal"].values,
        }).reset_index(drop=True)

        st.dataframe(
            trade_log,
            use_container_width=True,
            hide_index=True,
        )
        st.caption(f"Total transitions: {len(trade_log)}")
