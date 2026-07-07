import streamlit as st

st.set_page_config(
    page_title="VIX Signal Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("VIX Investment Timing System")
st.markdown(
    """
    This system uses VIX-based signals to identify optimal equity entry and exit points.

    **Navigate using the sidebar:**
    - **Daily Signal** — Current regime classification and recommended action
    - **Term Structure** — VIX/VIX3M ratio and contango/backwardation state
    - **Backtest** — Strategy performance vs buy-and-hold
    - **Alert Settings** — Configure notifications for regime changes
    """
)
