"""Alpha158-like features for one asset. This is not the qlib pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd


def lgbm_features(frame: pd.DataFrame, timeframe: str = "1d") -> pd.DataFrame:
    """Price and volume features used by the bundled LightGBM study.

    Daily bars use the same columns as that study. Hourly bars add a sine and
    cosine of the UTC hour, matching the hourly backtest only.
    """
    close = frame["close"]
    open_ = frame["open"]
    high = frame["high"]
    low = frame["low"]
    volume = frame["volume"]
    features = pd.DataFrame(index=frame.index)
    for lag in (1, 2, 3, 5, 10, 20, 30, 60):
        features[f"roc{lag}"] = close / close.shift(lag) - 1
    returns = close.pct_change()
    for window in (5, 10, 20, 30, 60):
        features[f"ma{window}"] = close / close.rolling(window).mean() - 1
        features[f"std{window}"] = returns.rolling(window).std()
        features[f"max{window}"] = close / high.rolling(window).max() - 1
        features[f"min{window}"] = close / low.rolling(window).min() - 1
        features[f"vma{window}"] = volume / volume.rolling(window).mean() - 1
        span = high.rolling(window).max() - low.rolling(window).min()
        features[f"rsv{window}"] = (close - low.rolling(window).min()) / (span + 1e-12)
    features["kmid"] = (close - open_) / open_
    features["klen"] = (high - low) / open_
    features["kup"] = (high - np.maximum(open_, close)) / open_
    features["klow"] = (np.minimum(open_, close) - low) / open_
    if timeframe == "1h":
        hour = pd.to_datetime(frame["ts"], unit="s").dt.hour
        features["hsin"] = np.sin(2 * np.pi * hour / 24.0)
        features["hcos"] = np.cos(2 * np.pi * hour / 24.0)
    elif timeframe != "1d":
        raise ValueError(f"unsupported timeframe {timeframe}")
    return features
