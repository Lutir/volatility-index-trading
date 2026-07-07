"""VIX term structure monitor — analyzes VIX/VIX3M ratio and rate of change."""

import numpy as np
import pandas as pd

from config.constants import (
    TERM_DEEP_CONTANGO,
    TERM_CONTANGO_UPPER,
    TERM_SIGNIFICANT_BACKWARDATION,
    TERM_SEVERE_BACKWARDATION,
    ROC_PERIOD,
    ROC_SPIKE_THRESHOLD,
)


def compute_term_ratio(vix: pd.Series, vix3m: pd.Series) -> pd.Series:
    """Return VIX / VIX3M ratio as a Series named 'term_ratio'."""
    ratio = vix / vix3m
    ratio.name = "term_ratio"
    return ratio


def classify_term_state(ratio: pd.Series) -> pd.Series:
    """Classify each ratio value into a term-structure regime.

    Returns a Series named 'term_state' with categorical labels:
      - Deep Contango (ratio < 0.85)
      - Normal Contango (0.85 <= ratio < 1.0)
      - Backwardation (1.0 <= ratio < 1.10)
      - Significant Backwardation (1.10 <= ratio < 1.20)
      - Severe Backwardation (ratio >= 1.20)
    """
    conditions = [
        ratio < TERM_DEEP_CONTANGO,
        (ratio >= TERM_DEEP_CONTANGO) & (ratio < TERM_CONTANGO_UPPER),
        (ratio >= TERM_CONTANGO_UPPER) & (ratio < TERM_SIGNIFICANT_BACKWARDATION),
        (ratio >= TERM_SIGNIFICANT_BACKWARDATION) & (ratio < TERM_SEVERE_BACKWARDATION),
        ratio >= TERM_SEVERE_BACKWARDATION,
    ]
    choices = [
        "Deep Contango",
        "Normal Contango",
        "Backwardation",
        "Significant Backwardation",
        "Severe Backwardation",
    ]
    state = pd.Series(np.select(conditions, choices, default="Unknown"), index=ratio.index, name="term_state")
    return state


def compute_rate_of_change(vix: pd.Series, periods: int = ROC_PERIOD) -> pd.Series:
    """Return percentage change of VIX over *periods* days.

    Formula: (vix - vix.shift(periods)) / vix.shift(periods)
    """
    shifted = vix.shift(periods)
    roc = (vix - shifted) / shifted
    roc.name = "vix_roc"
    return roc


def is_spike(roc: pd.Series, threshold: float = ROC_SPIKE_THRESHOLD) -> pd.Series:
    """Return boolean Series — True where roc >= threshold (e.g. 50% rise in 5 days)."""
    spike = roc >= threshold
    spike.name = "is_spike"
    return spike


def compute_term_structure(vix: pd.Series, vix3m: pd.Series) -> pd.DataFrame:
    """Orchestrator: build full term-structure DataFrame.

    Columns: term_ratio, term_state, vix_roc, is_spike
    """
    ratio = compute_term_ratio(vix, vix3m)
    state = classify_term_state(ratio)
    roc = compute_rate_of_change(vix)
    spike = is_spike(roc)

    df = pd.DataFrame({
        "term_ratio": ratio,
        "term_state": state,
        "vix_roc": roc,
        "is_spike": spike,
    })
    return df
