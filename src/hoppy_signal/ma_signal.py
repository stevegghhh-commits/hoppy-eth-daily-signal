"""20-day simple moving average (the vote) and an EMA20/EMA50 reference."""

from __future__ import annotations

import pandas as pd

from hoppy_signal.constants import MA_WINDOW


def sma_direction(close: pd.Series, window: int = MA_WINDOW) -> tuple[str, float]:
    """Down when the last close is below the simple average, otherwise up.

    Equality stays up, matching the study's SMA20 baseline.
    """
    if window < 2:
        raise ValueError("MA window must be at least 2")
    if len(close) < window:
        raise ValueError(f"need at least {window} closes for SMA{window}, got {len(close)}")
    average = float(close.rolling(window).mean().iloc[-1])
    last = float(close.iloc[-1])
    return ("down" if last < average else "up"), average


def ema_trend(close: pd.Series) -> tuple[str, float, float]:
    """Original trend reference. Mixed is possible, so this does not vote."""
    if len(close) < 50:
        raise ValueError("need at least 50 closes for the EMA20/EMA50 reference")
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
    last = float(close.iloc[-1])
    if last > ema20 and ema20 > ema50:
        trend = "up"
    elif last < ema20 and ema20 < ema50:
        trend = "down"
    else:
        trend = "mixed"
    return trend, ema20, ema50
