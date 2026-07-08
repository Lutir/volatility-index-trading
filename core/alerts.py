"""Regime transition detection and alert dispatch via webhooks and email."""

import os
import smtplib
from email.mime.text import MIMEText

import pandas as pd
import requests

from core.composite import get_current_signal


# Valid signals ordered by severity (low to high risk)
_SIGNAL_SEVERITY = {
    "INVEST": 0,
    "CAUTION": 1,
    "EXIT": 2,
    "BUY_THE_DIP": 3,  # Special: extreme fear = opportunity
}


def detect_transition(previous_signal: str, current_signal: str) -> dict | None:
    """Detect a meaningful regime transition between two signals.

    Parameters
    ----------
    previous_signal : str
        Previous composite signal (INVEST, CAUTION, EXIT, BUY_THE_DIP).
    current_signal : str
        Current composite signal.

    Returns
    -------
    dict or None
        None if no meaningful transition.
        Otherwise: {"type": str, "from": str, "to": str, "urgency": str}
    """
    if previous_signal == current_signal:
        return None

    # Define escalations (risk increasing)
    escalations = {
        ("INVEST", "CAUTION"),
        ("INVEST", "EXIT"),
        ("CAUTION", "EXIT"),
    }

    # De-escalations (risk decreasing or opportunity)
    de_escalations = {
        ("EXIT", "BUY_THE_DIP"),
        ("EXIT", "INVEST"),
        ("CAUTION", "INVEST"),
    }

    # Any transition to EXIT is an escalation
    if current_signal == "EXIT":
        transition_type = "escalation"
    elif (previous_signal, current_signal) in escalations:
        transition_type = "escalation"
    elif (previous_signal, current_signal) in de_escalations:
        transition_type = "de-escalation"
    elif current_signal == "BUY_THE_DIP":
        transition_type = "de-escalation"
    else:
        # Any other transition (e.g., BUY_THE_DIP -> INVEST, BUY_THE_DIP -> CAUTION)
        transition_type = "de-escalation" if _SIGNAL_SEVERITY.get(current_signal, 0) < _SIGNAL_SEVERITY.get(previous_signal, 0) else "escalation"

    # Urgency based on current signal
    if current_signal in ("EXIT", "BUY_THE_DIP"):
        urgency = "high"
    elif current_signal == "CAUTION":
        urgency = "medium"
    else:
        urgency = "low"

    return {
        "type": transition_type,
        "from": previous_signal,
        "to": current_signal,
        "urgency": urgency,
    }


def format_alert_message(signal_data: dict, transition: dict) -> str:
    """Format an alert message for dispatch.

    Parameters
    ----------
    signal_data : dict
        Keys: date, vix, signal, regime, term_state, rationale
    transition : dict
        Keys: type, from, to, urgency

    Returns
    -------
    str
        Formatted alert message with emoji and details.
    """
    urgency = transition["urgency"]
    if urgency == "high":
        emoji = "\U0001f6a8"  # Red rotating light
    elif urgency == "medium":
        emoji = "⚠️"  # Warning sign
    else:
        emoji = "✅"  # Green checkmark

    # Action text based on current signal
    action_map = {
        "EXIT": "Reduce equity exposure immediately. Move to cash or add hedges.",
        "BUY_THE_DIP": "Scale into equity positions.",
        "CAUTION": "Tighten stops and reduce risk slightly.",
        "INVEST": "Stay fully invested. Conditions are normal.",
    }
    action = action_map.get(transition["to"], "Review portfolio allocation.")

    message = (
        f"{emoji} VIX SIGNAL CHANGE: {transition['from']} → {transition['to']}\n"
        f"\n"
        f"Date: {signal_data['date']}\n"
        f"VIX: {signal_data['vix']}\n"
        f"Regime: {signal_data['regime']}\n"
        f"Term Structure: {signal_data['term_state']}\n"
        f"\n"
        f"Rationale: {signal_data['rationale']}\n"
        f"\n"
        f"Action: {action}"
    )

    return message


def send_webhook(url: str, message: str) -> bool:
    """Send alert message via webhook (Slack/Discord compatible).

    Parameters
    ----------
    url : str
        Webhook URL to POST to.
    message : str
        Alert message text.

    Returns
    -------
    bool
        True if request succeeded (2xx status), False otherwise.
    """
    try:
        payload = {"text": message, "content": message}
        response = requests.post(url, json=payload, timeout=10)
        return 200 <= response.status_code < 300
    except Exception:
        return False


def send_email(
    smtp_host: str,
    smtp_port: int,
    username: str,
    password: str,
    to_email: str,
    subject: str,
    body: str,
) -> bool:
    """Send alert message via email using SMTP with STARTTLS.

    Parameters
    ----------
    smtp_host : str
        SMTP server hostname.
    smtp_port : int
        SMTP server port.
    username : str
        SMTP authentication username.
    password : str
        SMTP authentication password.
    to_email : str
        Recipient email address.
    subject : str
        Email subject line.
    body : str
        Email body text.

    Returns
    -------
    bool
        True if email sent successfully, False otherwise.
    """
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = username
        msg["To"] = to_email

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.starttls()
            server.login(username, password)
            server.sendmail(username, [to_email], msg.as_string())

        return True
    except Exception:
        return False


def check_and_notify(
    vix: pd.Series,
    vix3m: pd.Series,
    previous_signal: str | None = None,
    webhook_url: str | None = None,
    email_config: dict | None = None,
) -> dict:
    """Orchestrate signal check, transition detection, and alert dispatch.

    Parameters
    ----------
    vix : pd.Series
        Daily VIX close prices.
    vix3m : pd.Series
        Daily VIX3M close prices.
    previous_signal : str or None
        Previous signal to compare against. If None, no alerting is performed.
    webhook_url : str or None
        Webhook URL for Slack/Discord notifications.
    email_config : dict or None
        Email config with keys: smtp_host, smtp_port, username, password, to_email

    Returns
    -------
    dict
        {"current_signal": str, "transition": dict|None, "alerted": bool}
    """
    signal_data = get_current_signal(vix, vix3m)
    current_signal = signal_data["signal"]

    # No previous signal — just return current state without alerting
    if previous_signal is None:
        return {
            "current_signal": current_signal,
            "transition": None,
            "alerted": False,
        }

    transition = detect_transition(previous_signal, current_signal)

    if transition is None:
        return {
            "current_signal": current_signal,
            "transition": None,
            "alerted": False,
        }

    # Format the alert message
    message = format_alert_message(signal_data, transition)
    alerted = False

    # Send webhook if configured
    if webhook_url:
        if send_webhook(webhook_url, message):
            alerted = True

    # Send email if configured
    if email_config:
        subject = f"VIX Signal: {transition['from']} -> {transition['to']}"
        if send_email(
            smtp_host=email_config["smtp_host"],
            smtp_port=email_config["smtp_port"],
            username=email_config["username"],
            password=email_config["password"],
            to_email=email_config["to_email"],
            subject=subject,
            body=message,
        ):
            alerted = True

    return {
        "current_signal": current_signal,
        "transition": transition,
        "alerted": alerted,
    }


if __name__ == "__main__":
    import sys

    import numpy as np
    import yfinance as yf

    from config.constants import DATA_START_VIX3M, TICKER_VIX, TICKER_VIX3M

    def _extract_close(df: pd.DataFrame, name: str) -> pd.Series:
        """Extract close prices from yfinance DataFrame."""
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

    # Fetch data directly (no streamlit dependency)
    print("Fetching VIX data...")
    vix_df = yf.download(TICKER_VIX, start=DATA_START_VIX3M, progress=False)
    vix = _extract_close(vix_df, "vix")

    print("Fetching VIX3M data...")
    vix3m_df = yf.download(TICKER_VIX3M, start=DATA_START_VIX3M, progress=False)
    vix3m = _extract_close(vix3m_df, "vix3m")

    if vix.empty or vix3m.empty:
        print("ERROR: Failed to fetch market data.")
        sys.exit(1)

    # Get current signal
    signal_data = get_current_signal(vix, vix3m)
    current_signal = signal_data["signal"]
    print(f"\nCurrent VIX Signal: {current_signal}")
    print(f"  Date: {signal_data['date']}")
    print(f"  VIX: {signal_data['vix']:.2f}")
    print(f"  Regime: {signal_data['regime']}")
    print(f"  Term Structure: {signal_data['term_state']}")
    print(f"  Rationale: {signal_data['rationale']}")

    # Check for previous signal from environment
    previous_signal = os.environ.get("PREVIOUS_SIGNAL")
    webhook_url = os.environ.get("WEBHOOK_URL")

    if previous_signal:
        transition = detect_transition(previous_signal, current_signal)
        if transition:
            message = format_alert_message(signal_data, transition)
            print(f"\n--- TRANSITION DETECTED ---")
            print(message)

            if webhook_url:
                success = send_webhook(webhook_url, message)
                print(f"\nWebhook sent: {success}")
        else:
            print(f"\nNo transition (signal unchanged: {current_signal})")
    else:
        print(f"\nNo previous signal set. Set PREVIOUS_SIGNAL env var to enable transition detection.")
        if webhook_url:
            # Still send a status update if webhook is configured
            status_msg = (
                f"VIX Daily Check | Signal: {current_signal} | "
                f"VIX: {signal_data['vix']:.2f} | "
                f"Regime: {signal_data['regime']}"
            )
            success = send_webhook(webhook_url, status_msg)
            print(f"Status webhook sent: {success}")
