"""
VIX regime-switching strategy based on Hsu (2025).

Uses a rolling 240-day window to compute dynamic thresholds for regime
classification. Signals:
    EXIT        — VIX crosses above mean + 1*SD  (risk-off)
    BUY_THE_DIP — VIX spikes above mean + 2*SD   (capitulation re-entry)
    HOLD        — no transition
"""

import pandas as pd

from config.constants import ROLLING_WINDOW, SD_EXIT_THRESHOLD, SD_REENTRY_THRESHOLD


def compute_regime_stats(vix: pd.Series, window: int = ROLLING_WINDOW) -> pd.DataFrame:
    """Compute rolling mean, std, and threshold bands for VIX.

    Parameters
    ----------
    vix : pd.Series
        Daily VIX closing values.
    window : int
        Rolling window size in trading days (default 240).

    Returns
    -------
    pd.DataFrame
        Columns: vix, rolling_mean, rolling_std, upper_1sd, upper_2sd
    """
    df = pd.DataFrame({"vix": vix.values}, index=vix.index)
    df["rolling_mean"] = df["vix"].rolling(window=window).mean()
    df["rolling_std"] = df["vix"].rolling(window=window).std()
    df["upper_1sd"] = df["rolling_mean"] + SD_EXIT_THRESHOLD * df["rolling_std"]
    df["upper_2sd"] = df["rolling_mean"] + SD_REENTRY_THRESHOLD * df["rolling_std"]
    return df


def classify_regime(vix: pd.Series, window: int = ROLLING_WINDOW) -> pd.DataFrame:
    """Classify each day into a VIX regime (Risk-On / Risk-Off).

    This is a stateful classification — the regime persists until a
    transition condition is met:
        Risk-On  -> Risk-Off : VIX > upper_1sd (EXIT)
        Risk-Off -> Risk-On  : VIX > upper_2sd (BUY_THE_DIP / capitulation)
                               OR VIX < rolling_mean (mean reversion)

    Parameters
    ----------
    vix : pd.Series
        Daily VIX closing values.
    window : int
        Rolling window size in trading days (default 240).

    Returns
    -------
    pd.DataFrame
        All columns from compute_regime_stats plus:
        - regime: "Risk-On" or "Risk-Off"
        - signal: "EXIT", "BUY_THE_DIP", or "HOLD"
    """
    df = compute_regime_stats(vix, window=window)

    regimes = []
    signals = []
    current_regime = "Risk-On"

    for i in range(len(df)):
        vix_val = df["vix"].iloc[i]
        mean_val = df["rolling_mean"].iloc[i]
        upper_1 = df["upper_1sd"].iloc[i]
        upper_2 = df["upper_2sd"].iloc[i]

        # Skip rows where stats are not yet available
        if pd.isna(mean_val):
            regimes.append(current_regime)
            signals.append("HOLD")
            continue

        if current_regime == "Risk-On":
            if vix_val > upper_1:
                current_regime = "Risk-Off"
                regimes.append(current_regime)
                signals.append("EXIT")
            else:
                regimes.append(current_regime)
                signals.append("HOLD")
        else:  # Risk-Off
            if vix_val > upper_2:
                current_regime = "Risk-On"
                regimes.append(current_regime)
                signals.append("BUY_THE_DIP")
            elif vix_val < mean_val:
                current_regime = "Risk-On"
                regimes.append(current_regime)
                signals.append("HOLD")
            else:
                regimes.append(current_regime)
                signals.append("HOLD")

    df["regime"] = regimes
    df["signal"] = signals
    return df
