"""Small, network-free checks for the vote, features, and candle rules."""

from __future__ import annotations

import numpy as np
import pandas as pd

from hoppy_signal.candles import daily_gap_warning, drop_incomplete
from hoppy_signal.constants import DAY
from hoppy_signal.features import lgbm_features
from hoppy_signal.ma_signal import sma_direction
from hoppy_signal.reporting import redact
from hoppy_signal.vote import direction, majority


def test_majority_counts_only_cast_votes():
    assert majority(["up", "up", "down"]) == ("up", 2, 1)
    assert majority(["down", "down", "up"]) == ("down", 1, 2)
    assert majority(["up", "down", None]) == ("tie", 1, 1)
    assert majority([None, None]) == (None, 0, 0)
    assert majority(["mixed", "up"]) == ("up", 1, 0)


def test_model_direction_is_strict():
    assert direction(101, 100) == "up"
    assert direction(100, 100) == "down"
    assert direction(99, 100) == "down"


def test_sma_matches_study_rule():
    close = pd.Series([10, 10, 10, 10, 1], dtype=float)
    label, average = sma_direction(close, window=5)
    assert average == 8.2
    assert label == "down"
    flat = pd.Series([2, 2, 2, 2, 2], dtype=float)
    assert sma_direction(flat, window=5)[0] == "up"


def test_feature_columns_match_the_daily_study():
    n = 80
    frame = pd.DataFrame(
        {
            "open": np.arange(n, dtype=float) + 1,
            "high": np.arange(n, dtype=float) + 2,
            "low": np.arange(n, dtype=float),
            "close": np.arange(n, dtype=float) + 1,
            "volume": np.ones(n),
            "ts": np.arange(n) * DAY,
        }
    )
    features = lgbm_features(frame, timeframe="1d")
    assert list(features.columns[:8]) == [f"roc{k}" for k in (1, 2, 3, 5, 10, 20, 30, 60)]
    assert features.shape[1] == 42
    assert features["roc1"].iloc[-1] > 0
    hourly = lgbm_features(frame, timeframe="1h")
    assert {"hsin", "hcos"} <= set(hourly.columns)


def test_incomplete_bar_and_gaps():
    rows = [{"ts": 0, "close": 1.0}, {"ts": DAY, "close": 2.0}]
    kept = drop_incomplete(rows, DAY, now=DAY)
    assert [row["ts"] for row in kept] == [0]
    warning = daily_gap_warning(pd.Series([0, DAY, DAY * 3]))
    assert warning is not None
    assert daily_gap_warning(pd.Series([0, DAY, DAY * 2])) is None


def test_redact_strips_credential_shapes():
    text = "failed hf_" + "exampletoken Bearer " + "abc.def"
    cleaned = redact(text)
    assert "exampletoken" not in cleaned
    assert "[redacted]" in cleaned
