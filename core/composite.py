"""Composite VIX signal — combines regime, term structure, and level into a single action."""

import pandas as pd

from config.constants import (
    ROLLING_WINDOW,
    VIX_LOW,
    VIX_MODERATE,
    VIX_HIGH,
    VIX_EXTREME,
    TERM_CONTANGO_UPPER,
    TERM_DEEP_CONTANGO,
)
from core.regime import classify_regime
from core.term_structure import compute_term_structure


def compute_composite(vix: pd.Series, vix3m: pd.Series) -> pd.DataFrame:
    """Compute the composite signal combining all sub-signals.

    Parameters
    ----------
    vix : pd.Series
        Daily VIX closes (aligned index with vix3m).
    vix3m : pd.Series
        Daily VIX3M closes.

    Returns
    -------
    pd.DataFrame
        Columns: vix, regime, regime_signal, term_ratio, term_state, vix_roc,
                 is_spike, vix_level, composite_signal, rationale
    """
    regime_df = classify_regime(vix, window=ROLLING_WINDOW)
    term_df = compute_term_structure(vix, vix3m)

    df = regime_df[["vix", "rolling_mean", "upper_1sd", "upper_2sd", "regime", "signal"]].copy()
    df = df.rename(columns={"signal": "regime_signal"})

    df["term_ratio"] = term_df["term_ratio"]
    df["term_state"] = term_df["term_state"]
    df["vix_roc"] = term_df["vix_roc"]
    df["is_spike"] = term_df["is_spike"]

    df["vix_level"] = _classify_vix_level(df["vix"])
    df["composite_signal"] = df.apply(_decision_matrix, axis=1)
    df["rationale"] = df.apply(_rationale, axis=1)

    return df


def _classify_vix_level(vix: pd.Series) -> pd.Series:
    """Classify absolute VIX level into buckets."""
    conditions = [
        vix < VIX_LOW,
        (vix >= VIX_LOW) & (vix < VIX_MODERATE),
        (vix >= VIX_MODERATE) & (vix < VIX_HIGH),
        (vix >= VIX_HIGH) & (vix < VIX_EXTREME),
        vix >= VIX_EXTREME,
    ]
    choices = ["low", "normal", "elevated", "high", "extreme"]
    import numpy as np
    return pd.Series(np.select(conditions, choices, default="unknown"), index=vix.index)


def _decision_matrix(row) -> str:
    """Map combined state to a single actionable signal.

    Priority order:
    1. Extreme VIX + capitulation spike → BUY_THE_DIP
    2. Regime EXIT signal → EXIT
    3. Elevated VIX + backwardation → EXIT
    4. Elevated VIX + contango → CAUTION
    5. Low VIX + deep contango → CAUTION (complacency warning)
    6. Otherwise → INVEST
    """
    vix_level = row["vix_level"]
    regime = row["regime"]
    regime_signal = row["regime_signal"]
    term_ratio = row["term_ratio"]
    is_spike = row["is_spike"]

    if vix_level in ("high", "extreme") and is_spike:
        return "BUY_THE_DIP"

    if regime_signal == "BUY_THE_DIP":
        return "BUY_THE_DIP"

    if regime_signal == "EXIT":
        return "EXIT"

    if regime == "Risk-Off":
        return "EXIT"

    if vix_level == "elevated" and term_ratio >= TERM_CONTANGO_UPPER:
        return "EXIT"

    if vix_level == "elevated":
        return "CAUTION"

    if vix_level in ("low", "normal") and pd.notna(term_ratio) and term_ratio < TERM_DEEP_CONTANGO:
        return "CAUTION"

    return "INVEST"


def _rationale(row) -> str:
    """Generate human-readable explanation for the composite signal."""
    signal = row["composite_signal"]
    vix_val = row["vix"]
    regime = row["regime"]
    term_state = row["term_state"]
    vix_level = row["vix_level"]

    if signal == "BUY_THE_DIP":
        return (
            f"VIX at {vix_val:.1f} ({vix_level}) with rapid spike — "
            f"capitulation likely. Consider scaling into equity positions."
        )
    if signal == "EXIT":
        if regime == "Risk-Off":
            return (
                f"VIX at {vix_val:.1f} breached dynamic threshold — "
                f"regime is Risk-Off. Reduce equity exposure."
            )
        return (
            f"VIX at {vix_val:.1f} ({vix_level}) with {term_state} — "
            f"elevated risk. Move to cash or hedge."
        )
    if signal == "CAUTION":
        if vix_level in ("low", "normal"):
            return (
                f"VIX at {vix_val:.1f} in {term_state} — "
                f"complacency warning. Stay invested but add hedges."
            )
        return (
            f"VIX at {vix_val:.1f} ({vix_level}) — "
            f"uncertainty rising. Tighten stops, reduce risk slightly."
        )
    return (
        f"VIX at {vix_val:.1f}, regime {regime}, {term_state} — "
        f"conditions normal. Stay fully invested."
    )


def get_current_signal(vix: pd.Series, vix3m: pd.Series) -> dict:
    """Return the latest composite signal as a dictionary."""
    df = compute_composite(vix, vix3m)
    last = df.iloc[-1]
    return {
        "date": str(last.name.date()) if hasattr(last.name, "date") else str(last.name),
        "vix": float(last["vix"]),
        "signal": last["composite_signal"],
        "regime": last["regime"],
        "term_state": last["term_state"],
        "term_ratio": float(last["term_ratio"]) if pd.notna(last["term_ratio"]) else None,
        "vix_roc": float(last["vix_roc"]) if pd.notna(last["vix_roc"]) else None,
        "rationale": last["rationale"],
    }
