"""VIX Term Structure visualization page."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(page_title="Term Structure", page_icon="📉")

from core.data import fetch_vix, fetch_vix3m
from core.term_structure import compute_term_ratio, classify_term_state
from config.constants import (
    DATA_START_VIX3M,
    TERM_DEEP_CONTANGO,
    TERM_CONTANGO_UPPER,
    TERM_SIGNIFICANT_BACKWARDATION,
    TERM_SEVERE_BACKWARDATION,
)

# ---------------------------------------------------------------------------
# Sidebar: date range selector
# ---------------------------------------------------------------------------
st.sidebar.header("Date Range")
lookback_options = {
    "1 Month": 21,
    "3 Months": 63,
    "6 Months": 126,
    "1 Year": 252,
    "3 Years": 756,
    "5 Years": 1260,
    "All": None,
}
lookback_label = st.sidebar.selectbox("Lookback period", list(lookback_options.keys()), index=3)
lookback_days = lookback_options[lookback_label]

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
vix = fetch_vix(start=DATA_START_VIX3M)
vix3m = fetch_vix3m(start=DATA_START_VIX3M)

# Align indices
common_idx = vix.index.intersection(vix3m.index)
vix = vix.loc[common_idx]
vix3m = vix3m.loc[common_idx]

ratio = compute_term_ratio(vix, vix3m)
state = classify_term_state(ratio)

# Apply lookback filter
if lookback_days is not None:
    vix = vix.iloc[-lookback_days:]
    vix3m = vix3m.iloc[-lookback_days:]
    ratio = ratio.loc[vix.index]
    state = state.loc[vix.index]

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("VIX Term Structure")

# ---------------------------------------------------------------------------
# Current State Card
# ---------------------------------------------------------------------------
current_ratio = ratio.iloc[-1]
current_state = state.iloc[-1]

state_colors = {
    "Deep Contango": "#00c853",
    "Normal Contango": "#66bb6a",
    "Backwardation": "#ff9800",
    "Significant Backwardation": "#f44336",
    "Severe Backwardation": "#b71c1c",
}
color = state_colors.get(current_state, "#ffffff")

st.markdown(
    f"""
    <div style="
        padding: 1rem 1.5rem;
        border-left: 5px solid {color};
        background: rgba(255,255,255,0.03);
        border-radius: 0.5rem;
        margin-bottom: 1.5rem;
    ">
        <span style="font-size: 1.3rem; font-weight: 600; color: {color};">
            {current_state}
        </span>
        <span style="font-size: 1.1rem; margin-left: 1rem; opacity: 0.8;">
            &mdash; ratio: {current_ratio:.3f}
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Chart 1: VIX vs VIX3M over time
# ---------------------------------------------------------------------------
st.subheader("VIX vs VIX3M")

fig1 = go.Figure()

fig1.add_trace(go.Scatter(
    x=vix.index, y=vix.values,
    name="VIX",
    line=dict(color="#42a5f5", width=1.5),
))

fig1.add_trace(go.Scatter(
    x=vix3m.index, y=vix3m.values,
    name="VIX3M",
    line=dict(color="#ffa726", width=1.5),
))

# Highlight backwardation periods (where VIX > VIX3M i.e. ratio >= 1.0)
backwardation_mask = ratio >= TERM_CONTANGO_UPPER
in_backwardation = False
start_date = None

for i in range(len(backwardation_mask)):
    if backwardation_mask.iloc[i] and not in_backwardation:
        in_backwardation = True
        start_date = backwardation_mask.index[i]
    elif not backwardation_mask.iloc[i] and in_backwardation:
        in_backwardation = False
        end_date = backwardation_mask.index[i]
        fig1.add_vrect(
            x0=start_date, x1=end_date,
            fillcolor="rgba(244, 67, 54, 0.1)",
            layer="below",
            line_width=0,
        )

# Close final backwardation region if it extends to end
if in_backwardation:
    fig1.add_vrect(
        x0=start_date, x1=backwardation_mask.index[-1],
        fillcolor="rgba(244, 67, 54, 0.1)",
        layer="below",
        line_width=0,
    )

fig1.update_layout(
    xaxis=dict(
        rangeselector=dict(
            buttons=[
                dict(count=1, label="1M", step="month", stepmode="backward"),
                dict(count=3, label="3M", step="month", stepmode="backward"),
                dict(count=6, label="6M", step="month", stepmode="backward"),
                dict(count=1, label="1Y", step="year", stepmode="backward"),
                dict(count=5, label="5Y", step="year", stepmode="backward"),
                dict(step="all", label="All"),
            ],
            bgcolor="rgba(50,50,50,0.5)",
            activecolor="rgba(100,100,100,0.8)",
        ),
        rangeslider=dict(visible=False),
    ),
    yaxis_title="Level",
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=40, r=20, t=40, b=40),
    height=420,
)

st.plotly_chart(fig1, use_container_width=True)

# ---------------------------------------------------------------------------
# Chart 2: VIX/VIX3M Ratio with threshold bands
# ---------------------------------------------------------------------------
st.subheader("VIX/VIX3M Ratio")

fig2 = go.Figure()

# Deep contango fill (below 0.85)
fig2.add_trace(go.Scatter(
    x=ratio.index, y=[TERM_DEEP_CONTANGO] * len(ratio),
    fill="tozeroy",
    fillcolor="rgba(0, 200, 83, 0.07)",
    line=dict(width=0),
    showlegend=False,
    hoverinfo="skip",
))

# Backwardation fill (above 1.0) — use a high ceiling
ceiling = max(ratio.max() * 1.1, 1.5)
fig2.add_trace(go.Scatter(
    x=ratio.index, y=[ceiling] * len(ratio),
    line=dict(width=0),
    showlegend=False,
    hoverinfo="skip",
))
fig2.add_trace(go.Scatter(
    x=ratio.index, y=[TERM_CONTANGO_UPPER] * len(ratio),
    fill="tonexty",
    fillcolor="rgba(244, 67, 54, 0.07)",
    line=dict(width=0),
    showlegend=False,
    hoverinfo="skip",
))

# Ratio line
fig2.add_trace(go.Scatter(
    x=ratio.index, y=ratio.values,
    name="VIX/VIX3M Ratio",
    line=dict(color="#ab47bc", width=2),
))

# Threshold lines
fig2.add_hline(
    y=TERM_DEEP_CONTANGO, line_dash="dash", line_color="#00c853", line_width=1,
    annotation_text="Deep Contango (0.85)", annotation_position="bottom right",
    annotation_font_color="#00c853",
)
fig2.add_hline(
    y=TERM_CONTANGO_UPPER, line_dash="solid", line_color="#f44336", line_width=1.5,
    annotation_text="Backwardation (1.0)", annotation_position="top right",
    annotation_font_color="#f44336",
)
fig2.add_hline(
    y=TERM_SIGNIFICANT_BACKWARDATION, line_dash="dot", line_color="#ff7043", line_width=1,
    annotation_text="Significant (1.10)", annotation_position="top right",
    annotation_font_color="#ff7043",
)
fig2.add_hline(
    y=TERM_SEVERE_BACKWARDATION, line_dash="dot", line_color="#b71c1c", line_width=1,
    annotation_text="Severe (1.20)", annotation_position="top right",
    annotation_font_color="#b71c1c",
)

fig2.update_layout(
    yaxis_title="Ratio",
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=40, r=20, t=20, b=40),
    height=380,
    showlegend=False,
)

st.plotly_chart(fig2, use_container_width=True)

# ---------------------------------------------------------------------------
# Statistics Panel
# ---------------------------------------------------------------------------
st.subheader("Statistics")

total_days = len(ratio)
contango_days = int((ratio < TERM_CONTANGO_UPPER).sum())
backwardation_days = total_days - contango_days

pct_contango = contango_days / total_days * 100 if total_days > 0 else 0
pct_backwardation = backwardation_days / total_days * 100 if total_days > 0 else 0

# Calculate average backwardation episode duration
backwardation_series = (ratio >= TERM_CONTANGO_UPPER).astype(int)
transitions = backwardation_series.diff().fillna(0)
episode_starts = transitions[transitions == 1].index
episode_ends = transitions[transitions == -1].index

# Handle edge cases
if len(episode_starts) > 0 and len(episode_ends) > 0:
    if episode_ends[0] < episode_starts[0]:
        episode_ends = episode_ends[1:]
    if len(episode_starts) > len(episode_ends):
        # Last episode is still ongoing — use last date as provisional end
        episode_ends = episode_ends.append(pd.DatetimeIndex([ratio.index[-1]]))
    durations = [(end - start).days for start, end in zip(episode_starts, episode_ends)]
    avg_duration = sum(durations) / len(durations) if durations else 0
elif backwardation_days > 0 and len(episode_starts) == 0:
    # Entire period is in backwardation (started before data)
    avg_duration = total_days
else:
    avg_duration = 0

# Current streak
current_is_backwardation = ratio.iloc[-1] >= TERM_CONTANGO_UPPER
streak = 0
for i in range(len(ratio) - 1, -1, -1):
    if (ratio.iloc[i] >= TERM_CONTANGO_UPPER) == current_is_backwardation:
        streak += 1
    else:
        break

streak_label = "Backwardation" if current_is_backwardation else "Contango"

col1, col2, col3, col4 = st.columns(4)
col1.metric("Days in Contango", f"{pct_contango:.1f}%", f"{contango_days} days")
col2.metric("Days in Backwardation", f"{pct_backwardation:.1f}%", f"{backwardation_days} days")
col3.metric("Avg Backwardation Episode", f"{avg_duration:.1f} days")
col4.metric("Current Streak", f"{streak} days", streak_label)
