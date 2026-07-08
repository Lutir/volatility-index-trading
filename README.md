# VIX Investment Timing System

A VIX-based equity timing system that uses volatility regime detection, term structure analysis, and composite signals to identify optimal entry/exit points for S&P 500 investments.

## Signals

| Signal | Meaning | Action |
|--------|---------|--------|
| **INVEST** | Conditions normal | Stay fully invested |
| **CAUTION** | Uncertainty rising | Reduce risk slightly |
| **EXIT** | High drawdown risk | Move to cash |
| **BUY_THE_DIP** | Capitulation likely | Scale into positions |

## Architecture

```
core/
├── data.py            # yfinance data fetching + caching
├── regime.py          # Rolling 240-day regime detector
├── term_structure.py  # VIX/VIX3M ratio analysis
├── composite.py       # Decision matrix → final signal
├── backtest.py        # Vectorized backtesting engine
└── alerts.py          # Webhook/email notifications
```

## Quick Start

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Strategy Logic

Based on peer-reviewed research (Hsu 2025, Simon & Campasano 2014):

1. **Regime Detection**: Rolling 240-day VIX mean/SD. Exit when VIX > mean+1SD, re-enter on capitulation (mean+2SD) or mean reversion.
2. **Term Structure**: VIX/VIX3M ratio classifies contango (normal) vs backwardation (stress).
3. **Composite Signal**: Combines VIX level, regime, term structure, and rate of change into a single action.

## Backtest Results (2007-2024)

The strategy historically outperforms buy-and-hold SPY while reducing max drawdown, exiting the market only ~6% of trading days.

## Automated Alerts

GitHub Actions checks the signal daily at 4 PM ET (market close) and sends webhook notifications on regime transitions.

## Deployment

Connect this repo to [Streamlit Cloud](https://share.streamlit.io) and set `app.py` as the main file.

Configure secrets in Streamlit Cloud dashboard:
- `WEBHOOK_URL` — Slack/Discord webhook for alerts
