"""Offline daily run against the bundled Coinbase sample."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from hoppy_signal.candles import load_candle_frame
from hoppy_signal.cli import main
from hoppy_signal.lgbm_signal import chunk_start_index, predict_returns
from hoppy_signal.paths import repo_root
from hoppy_signal.vote import direction


def _sample():
    return repo_root() / "data" / "sample" / "eth_1d.csv"


def test_retrain_grid_stays_anchored_on_the_sample():
    frame = load_candle_frame(_sample())
    reference = pd.read_csv(repo_root() / "data" / "reference" / "preds" / "lgbm_1d_s1.csv")
    first = int(reference["t"].iloc[0])
    assert chunk_start_index(frame["ts"], first) == first
    assert chunk_start_index(frame["ts"], int(reference["t"].iloc[29])) == first
    assert chunk_start_index(frame["ts"], int(reference["t"].iloc[30])) == int(reference["t"].iloc[30])
    last = len(frame) - 1
    assert str(pd.Timestamp(frame["timestamps"].iloc[chunk_start_index(frame["ts"], last)]).date()) == "2026-12-06"
    assert float(frame["close"].iloc[last]) == 1449.03
    assert str(pd.Timestamp(frame["timestamps"].iloc[last]).date()) == "2026-12-11"


def test_lightgbm_matches_recorded_daily_predictions():
    frame = load_candle_frame(_sample())
    reference = pd.read_csv(repo_root() / "data" / "reference" / "preds" / "lgbm_1d_s1.csv")
    picks = [reference.iloc[0], reference.iloc[30], reference.iloc[-1]]
    indices = [int(row.t) for row in picks]
    last = len(frame) - 1
    forecast = predict_returns(frame, indices + [last])
    for row in picks:
        index = int(row.t)
        close_t = float(frame["close"].iloc[index])
        ours = close_t * (1.0 + forecast[index][0])
        assert ours == pytest.approx(float(row.pred_close), abs=0.05)
        assert direction(ours, close_t) == direction(float(row.pred_close), float(row.close_t))
    live_close = float(frame["close"].iloc[last])
    live = live_close * (1.0 + forecast[last][0])
    assert forecast[last][1] == "2026-12-06"
    # Recorded by the original daily runner on this same sample: 1456.73, up.
    assert live == pytest.approx(1456.73, abs=0.05)
    assert direction(live, live_close) == "up"


def test_offline_command_writes_the_decision_file(tmp_path):
    sample = _sample()
    code = main(
        [
            "run",
            "--offline",
            "--no-kronos",
            "--hourly",
            "--data",
            str(sample),
            "--output",
            str(tmp_path),
            "--check",
            "2",
        ]
    )
    assert code == 0
    payload = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    for key in (
        "date",
        "lgbm_direction",
        "kronos_direction",
        "ma_direction",
        "majority_direction",
        "predicted_close",
        "notes",
    ):
        assert key in payload
    assert payload["timezone"] == "Asia/Kuala_Lumpur"
    assert payload["ok"] is True
    assert payload["lgbm_direction"] == "up"
    assert payload["ma_direction"] in {"up", "down"}
    assert payload["kronos_direction"] is None
    assert payload["majority_direction"] in {"up", "down", "tie"}
    assert payload["predicted_close"] == pytest.approx(1456.73, abs=0.05)
    assert "not investment advice" in payload["notes"]
    assert payload["data"]["source"].startswith("file:")
    assert payload["data"]["hourly_bars"] > 1000
    assert payload["lightgbm"]["prob_up"] is None
    assert payload["lightgbm"]["model_trained_at_chunk_start"] == "2026-12-06"
    assert len(payload["check_vs_reference"]) == 2
    assert payload["check_vs_reference"][0]["lgbm_dir_same"] is True
    history = (tmp_path / "history.csv").read_text(encoding="utf-8").splitlines()
    assert history[0].startswith("date,timezone,")
    assert len(history) == 2
    again = main(["run", "--offline", "--no-kronos", "--data", str(sample), "--output", str(tmp_path)])
    assert again == 0
    assert len((tmp_path / "history.csv").read_text(encoding="utf-8").splitlines()) == 3
