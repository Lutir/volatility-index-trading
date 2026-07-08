"""Alert Settings page for configuring and testing webhook notifications."""

import streamlit as st

from core.alerts import send_webhook

st.set_page_config(page_title="Alert Settings", page_icon="\U0001f514")

st.title("\U0001f514 Alert Settings")
st.caption("Configure notifications for VIX regime signal changes.")

# --- Initialize session state ---
if "webhook_url" not in st.session_state:
    st.session_state["webhook_url"] = ""
if "alert_prefs" not in st.session_state:
    st.session_state["alert_prefs"] = {
        "EXIT": True,
        "BUY_THE_DIP": True,
        "CAUTION": False,
        "INVEST": False,
    }
if "recent_alerts" not in st.session_state:
    st.session_state["recent_alerts"] = []

# --- Webhook Configuration ---
st.header("Webhook Configuration")

webhook_url = st.text_input(
    "Webhook URL (Slack or Discord)",
    value=st.session_state["webhook_url"],
    placeholder="https://hooks.slack.com/services/... or https://discord.com/api/webhooks/...",
    help=(
        "**Slack:** Go to your Slack workspace settings > Apps > Incoming Webhooks > "
        "Add New Webhook to Workspace, then copy the URL.\n\n"
        "**Discord:** Go to Server Settings > Integrations > Webhooks > New Webhook, "
        "then copy the URL."
    ),
)
st.session_state["webhook_url"] = webhook_url

st.divider()

# --- Test Alert ---
st.header("Test Alert")

if st.button("Send Test Alert", type="primary"):
    if not webhook_url.strip():
        st.error("Please enter a webhook URL above before sending a test alert.")
    else:
        test_message = (
            "\U0001f9ea VIX Alert System Test — "
            "This is a test notification from your VIX Signal Dashboard."
        )
        success = send_webhook(webhook_url.strip(), test_message)
        if success:
            st.success("Test alert sent successfully!")
            # Record in recent alerts
            st.session_state["recent_alerts"].insert(0, {
                "type": "Test",
                "message": test_message,
            })
            # Keep only last 5
            st.session_state["recent_alerts"] = st.session_state["recent_alerts"][:5]
        else:
            st.error(
                "Failed to send test alert. Please verify your webhook URL is correct "
                "and the endpoint is active."
            )

st.divider()

# --- Alert Preferences ---
st.header("Alert Preferences")
st.write("Select which signal transitions should trigger an alert:")

prefs = st.session_state["alert_prefs"]

prefs["EXIT"] = st.checkbox(
    "Alert on EXIT signals",
    value=prefs["EXIT"],
    help="Triggered when the composite signal escalates to EXIT (reduce equity exposure).",
)
prefs["BUY_THE_DIP"] = st.checkbox(
    "Alert on BUY_THE_DIP signals",
    value=prefs["BUY_THE_DIP"],
    help="Triggered when extreme fear creates a buying opportunity.",
)
prefs["CAUTION"] = st.checkbox(
    "Alert on CAUTION signals",
    value=prefs["CAUTION"],
    help="Triggered when the signal moves to CAUTION (tighten stops).",
)
prefs["INVEST"] = st.checkbox(
    "Alert on return to INVEST",
    value=prefs["INVEST"],
    help="Triggered when conditions normalize back to INVEST (stay fully invested).",
)

st.session_state["alert_prefs"] = prefs

st.divider()

# --- Recent Alerts ---
st.header("Recent Alerts")

if st.session_state["recent_alerts"]:
    for i, alert in enumerate(st.session_state["recent_alerts"], 1):
        st.text(f"{i}. [{alert['type']}] {alert['message'][:80]}...")
else:
    st.info("No alerts sent this session. Send a test alert above to see it here.")

st.divider()

# --- Info Section ---
st.header("Automated Daily Alerts")
st.info(
    "For automated daily alerts, the GitHub Actions workflow handles signal checking "
    "and notification dispatch.\n\n"
    "**Schedule:** Checks run at **4:00 PM ET every weekday** after market close.\n\n"
    "See the workflow file: `.github/workflows/daily_alert.yml`"
)
