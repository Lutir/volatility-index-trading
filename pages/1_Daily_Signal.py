"""Daily VIX Signal — primary dashboard page showing current market signal."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(page_title="Daily Signal", page_icon="\U0001F4C8")

from core.data import fetch_vix, fetch_vix3m
from core.composite import compute_composite, get_current_signal
from config.constants import DATA_START_VIX3M

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SIGNAL_COLORS = {
    "INVEST": "#00c853",
    "CAUTION": "#ffc107",
    "EXIT": "#d32f2f",
    "BUY_THE_DIP": "#2196f3",
}

SIGNAL_LABELS = {
    "INVEST": "INVEST",
    "CAUTION": "CAUTION",
    "EXIT": "EXIT",
    "BUY_THE_DIP": "BUY THE DIP",
}

SIGNAL_DESCRIPTIONS = {
    "INVEST": "Conditions normal. Stay fully invested in equities.",
    "CAUTION": "Uncertainty rising. Tighten stops, consider hedges.",
    "EXIT": "High risk of drawdown. Move to cash or hedge.",
    "BUY_THE_DIP": "Capitulation likely. Scale into equity positions.",
}

# ---------------------------------------------------------------------------
# Sidebar — Signal legend
# ---------------------------------------------------------------------------

st.sidebar.header("Signal Guide")
st.sidebar.markdown("---")
for sig, desc in SIGNAL_DESCRIPTIONS.items():
    color = SIGNAL_COLORS[sig]
    label = SIGNAL_LABELS[sig]
    st.sidebar.markdown(
        f'<span style="color:{color}; font-weight:bold;">{label}</span>: {desc}',
        unsafe_allow_html=True,
    )
st.sidebar.markdown("---")
st.sidebar.caption(
    "Signals combine VIX level, regime classification (rolling 240-day mean/SD), "
    "term structure (VIX/VIX3M ratio), and 5-day rate of change."
)

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


@st.cache_data(ttl=3600, show_spinner="Fetching market data...")
def load_data():
    """Fetch VIX and VIX3M data and compute composite signal."""
    vix = fetch_vix(start=DATA_START_VIX3M)
    vix3m = fetch_vix3m(start=DATA_START_VIX3M)
    # Align on common dates
    common_idx = vix.index.intersection(vix3m.index)
    vix = vix.loc[common_idx]
    vix3m = vix3m.loc[common_idx]
    df = compute_composite(vix, vix3m)
    current = get_current_signal(vix, vix3m)
    return df, current


# ---------------------------------------------------------------------------
# Main content
# ---------------------------------------------------------------------------

st.title("Daily VIX Signal")

try:
    df, current = load_data()
except Exception as e:
    st.error(f"Failed to load market data: {e}")
    st.stop()

# Subtitle with last update
st.caption(f"Last updated: **{current['date']}** (market close)")

# ---------------------------------------------------------------------------
# Signal Card — large centered display
# ---------------------------------------------------------------------------

signal = current["signal"]
color = SIGNAL_COLORS.get(signal, "#757575")
label = SIGNAL_LABELS.get(signal, signal)
vix_value = current["vix"]

st.markdown("---")

col_left, col_center, col_right = st.columns([1, 2, 1])
with col_center:
    st.markdown(
        f"""
        <div style="
            text-align: center;
            padding: 2rem 1rem;
            border-radius: 16px;
            background: linear-gradient(135deg, {color}22, {color}11);
            border: 2px solid {color};
            margin-bottom: 1rem;
        ">
            <p style="
                font-size: 0.9rem;
                color: #888;
                margin: 0 0 0.5rem 0;
                text-transform: uppercase;
                letter-spacing: 2px;
            ">Current Signal</p>
            <h1 style="
                font-size: 3.5rem;
                font-weight: 800;
                color: {color};
                margin: 0;
                line-height: 1.1;
            ">{label}</h1>
            <p style="
                font-size: 1.5rem;
                color: #ccc;
                margin: 0.8rem 0 0 0;
            ">VIX: <strong>{vix_value:.2f}</strong></p>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# Sub-signal breakdown — 4 columns
# ---------------------------------------------------------------------------

st.markdown("### Signal Components")

col1, col2, col3, col4 = st.columns(4)

# VIX Level
vix_level = df.iloc[-1]["vix_level"].capitalize()
with col1:
    st.metric(
        label="VIX Level",
        value=f"{vix_level}",
        delta=f"{vix_value:.1f}",
        delta_color="off",
    )

# Regime
regime = current["regime"]
regime_icon = "Risk-On" if regime == "Risk-On" else "Risk-Off"
with col2:
    st.metric(
        label="Regime",
        value=regime_icon,
        delta="Favorable" if regime == "Risk-On" else "Unfavorable",
        delta_color="normal" if regime == "Risk-On" else "inverse",
    )

# Term Structure
term_state = current["term_state"]
term_ratio = current["term_ratio"]
term_display = term_state if term_state else "N/A"
with col3:
    st.metric(
        label="Term Structure",
        value=term_display,
        delta=f"Ratio: {term_ratio:.3f}" if term_ratio else "N/A",
        delta_color="off",
    )

# Rate of Change
vix_roc = current["vix_roc"]
with col4:
    roc_display = f"{vix_roc:+.1%}" if vix_roc is not None else "N/A"
    st.metric(
        label="Rate of Change (5d)",
        value=roc_display,
        delta="Spike" if vix_roc and vix_roc > 0.5 else None,
        delta_color="inverse" if vix_roc and vix_roc > 0.5 else "off",
    )

# ---------------------------------------------------------------------------
# Rationale box
# ---------------------------------------------------------------------------

st.markdown("### Rationale")

rationale = current["rationale"]
if signal == "INVEST":
    st.success(rationale)
elif signal == "CAUTION":
    st.warning(rationale)
elif signal == "EXIT":
    st.error(rationale)
elif signal == "BUY_THE_DIP":
    st.info(rationale)

# ---------------------------------------------------------------------------
# Signal History — last 30 trading days
# ---------------------------------------------------------------------------

st.markdown("---")
st.markdown("### Signal History (Last 30 Trading Days)")

history = df.tail(30).copy()

# Plotly chart: VIX line with colored background bands
fig = make_subplots(rows=1, cols=1)

# Add colored background bands for each signal period
signal_changes = history["composite_signal"].ne(history["composite_signal"].shift())
signal_groups = signal_changes.cumsum()

for group_id in signal_groups.unique():
    mask = signal_groups == group_id
    group_data = history[mask]
    if group_data.empty:
        continue
    sig = group_data["composite_signal"].iloc[0]
    bg_color = SIGNAL_COLORS.get(sig, "#757575")

    x_start = group_data.index[0]
    x_end = group_data.index[-1]

    fig.add_vrect(
        x0=x_start,
        x1=x_end,
        fillcolor=bg_color,
        opacity=0.08,
        layer="below",
        line_width=0,
    )

# VIX line
fig.add_trace(
    go.Scatter(
        x=history.index,
        y=history["vix"],
        mode="lines+markers",
        name="VIX",
        line=dict(color="#e0e0e0", width=2.5),
        marker=dict(
            size=6,
            color=[SIGNAL_COLORS.get(s, "#757575") for s in history["composite_signal"]],
            line=dict(width=1, color="#333"),
        ),
        hovertemplate="<b>%{x|%b %d}</b><br>VIX: %{y:.2f}<extra></extra>",
    )
)

# Upper 1SD threshold line
fig.add_trace(
    go.Scatter(
        x=history.index,
        y=history["upper_1sd"],
        mode="lines",
        name="Exit Threshold (Mean + 1 SD)",
        line=dict(color="#d32f2f", width=1, dash="dash"),
        hovertemplate="Exit threshold: %{y:.2f}<extra></extra>",
    )
)

# Rolling mean line
fig.add_trace(
    go.Scatter(
        x=history.index,
        y=history["rolling_mean"],
        mode="lines",
        name="Rolling Mean (240d)",
        line=dict(color="#888888", width=1, dash="dot"),
        hovertemplate="Mean: %{y:.2f}<extra></extra>",
    )
)

fig.update_layout(
    height=380,
    margin=dict(l=0, r=0, t=30, b=0),
    xaxis=dict(
        showgrid=False,
        tickformat="%b %d",
    ),
    yaxis=dict(
        title="VIX",
        showgrid=True,
        gridcolor="rgba(128,128,128,0.1)",
    ),
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="right",
        x=1,
    ),
    plot_bgcolor="rgba(0,0,0,0)",
    paper_bgcolor="rgba(0,0,0,0)",
    hovermode="x unified",
)

st.plotly_chart(fig, use_container_width=True)

# Compact table
st.markdown("#### Detail Table")
table_data = history[["vix", "composite_signal", "regime", "term_state", "vix_roc"]].copy()
table_data.index = table_data.index.strftime("%Y-%m-%d")
table_data.columns = ["VIX", "Signal", "Regime", "Term Structure", "RoC (5d)"]
table_data["VIX"] = table_data["VIX"].map("{:.2f}".format)
table_data["RoC (5d)"] = table_data["RoC (5d)"].map(
    lambda x: f"{x:+.1%}" if pd.notna(x) else "N/A"
)
table_data = table_data.iloc[::-1]  # Most recent first

st.dataframe(
    table_data,
    use_container_width=True,
    height=400,
    column_config={
        "Signal": st.column_config.TextColumn(
            "Signal",
            help="Composite VIX signal",
        ),
    },
)
