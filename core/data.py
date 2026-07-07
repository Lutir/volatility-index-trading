import pandas as pd
import yfinance as yf
import streamlit as st

from config.constants import (
    TICKER_VIX,
    TICKER_VIX3M,
    TICKER_SPY,
    DATA_START_VIX,
    DATA_START_VIX3M,
    CACHE_TTL_MARKET,
)


@st.cache_data(ttl=CACHE_TTL_MARKET)
def fetch_vix(start: str = DATA_START_VIX, end: str | None = None) -> pd.Series:
    df = yf.download(TICKER_VIX, start=start, end=end, progress=False)
    return _extract_close(df, "vix")


@st.cache_data(ttl=CACHE_TTL_MARKET)
def fetch_vix3m(start: str = DATA_START_VIX3M, end: str | None = None) -> pd.Series:
    df = yf.download(TICKER_VIX3M, start=start, end=end, progress=False)
    return _extract_close(df, "vix3m")


@st.cache_data(ttl=CACHE_TTL_MARKET)
def fetch_spy(start: str = DATA_START_VIX, end: str | None = None) -> pd.DataFrame:
    df = yf.download(TICKER_SPY, start=start, end=end, progress=False)
    close = _extract_close(df, "spy")
    returns = close.pct_change()
    return pd.DataFrame({"spy": close, "spy_return": returns})


def fetch_all(start: str = DATA_START_VIX3M, end: str | None = None) -> pd.DataFrame:
    vix = fetch_vix(start=start, end=end)
    vix3m = fetch_vix3m(start=start, end=end)
    spy = fetch_spy(start=start, end=end)

    merged = pd.concat([vix, vix3m, spy], axis=1, join="inner")
    merged.index.name = "date"
    return merged.dropna()


def _extract_close(df: pd.DataFrame, name: str) -> pd.Series:
    if df.empty:
        return pd.Series(dtype=float, name=name)
    if isinstance(df.columns, pd.MultiIndex):
        close = df.xs("Close", axis=1, level=0).iloc[:, 0]
    elif "Close" in df.columns:
        close = df["Close"]
    else:
        close = df.iloc[:, 0]
    close = close.squeeze()
    close.name = name
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close
