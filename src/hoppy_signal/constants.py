"""Shared settings for the daily ETH-USD research signal."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

DAY = 86400
HOUR = 3600
LOOKBACK = 400
LGBM_RETRAIN_DAYS = 30
LGBM_RETRAIN_HOURS = 168
# First out-of-sample daily bar of the bundled backtest (2025-12-11 00:00 UTC).
# Keeping this fixed stops the 30-day retrain grid from sliding as new days arrive.
ANCHOR_TS = 1765411200
MA_WINDOW = 20
MIN_DAILY_BARS = 130
KRONOS_MODEL = "NeoQuasar/Kronos-small"
KRONOS_TOKENIZER = "NeoQuasar/Kronos-Tokenizer-base"
KRONOS_SAMPLES = 10
KRONOS_RUNS = 5
KRONOS_TEMPERATURE = 1.0
KRONOS_TOP_P = 0.9
COINBASE_CANDLES = "https://api.exchange.coinbase.com/products/ETH-USD/candles"
USER_AGENT = "hoppy-eth-daily-signal"
PRICE_COLUMNS = ["open", "high", "low", "close", "volume"]

LGBM_MODEL_NOTE = (
    "LightGBM regressor of the next-bar return. qlib-style Alpha158-like "
    "price and volume features, walk-forward retrain every 30 daily bars. "
    "Not the qlib pipeline. prob_up is null because this is not a classifier."
)
KRONOS_MODEL_NOTE = (
    "NeoQuasar/Kronos-small zero-shot, lookback 400, pred_len 1, T 1.0, "
    "top_p 0.9, sample_count 10, mean across seeded runs."
)
DISCLAIMER = (
    "Research only, not investment advice. A prior 365-day backtest on a "
    "falling ETH year showed about 52.2% (LightGBM) and 51.1% (Kronos-small) "
    "daily directional accuracy, not reliably better than chance."
)


def kuala_lumpur() -> dt.tzinfo:
    """Asia/Kuala_Lumpur. Malaysia does not observe daylight saving time."""
    try:
        return ZoneInfo("Asia/Kuala_Lumpur")
    except Exception:
        return dt.timezone(dt.timedelta(hours=8))
