#!/usr/bin/env python
"""Walk-forward LightGBM backtest on the bundled ETH-USD candles.

Same features and hyperparameters as the daily signal. This is research only.

Usage:
  python scripts/backtest/lgbm_bt.py --tf 1d
  python scripts/backtest/lgbm_bt.py --tf 1h --test-days 365
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hoppy_signal.candles import load_candle_frame  # noqa: E402
from hoppy_signal.constants import LGBM_RETRAIN_DAYS, LGBM_RETRAIN_HOURS  # noqa: E402
from hoppy_signal.features import lgbm_features  # noqa: E402
from hoppy_signal.lgbm_signal import make_regressor, training_index  # noqa: E402
from hoppy_signal.paths import repo_root  # noqa: E402


def candle_path(timeframe: str, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    root = repo_root()
    cache = root / "data" / "cache" / f"eth_{timeframe}.csv"
    sample = root / "data" / "sample" / f"eth_{timeframe}.csv"
    return cache if cache.is_file() else sample


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Walk-forward LightGBM backtest")
    parser.add_argument("--tf", default="1d", choices=("1d", "1h"))
    parser.add_argument("--test-days", type=int, default=365)
    parser.add_argument("--candles", default=None, help="Candle CSV. Default: data/cache if present, else data/sample.")
    args = parser.parse_args(argv)
    path = candle_path(args.tf, args.candles)
    frame = load_candle_frame(path)
    features = lgbm_features(frame, timeframe=args.tf)
    labels = frame["close"].shift(-1) / frame["close"] - 1
    test_start = int(frame["ts"].iloc[-1]) - args.test_days * 86400
    test_idx = [i for i in range(len(frame) - 1) if int(frame["ts"].iloc[i]) >= test_start]
    retrain = LGBM_RETRAIN_HOURS if args.tf == "1h" else LGBM_RETRAIN_DAYS
    rows = []
    for start in range(0, len(test_idx), retrain):
        chunk = test_idx[start : start + retrain]
        t0 = chunk[0]
        train = training_index(features, labels, t0)
        model = make_regressor()
        model.fit(features.loc[train], labels.loc[train])
        forecast = model.predict(features.loc[chunk])
        for index, pred in zip(chunk, forecast):
            close_t = float(frame["close"].iloc[index])
            rows.append(
                (
                    index,
                    int(frame["ts"].iloc[index]),
                    close_t,
                    close_t * (1.0 + float(pred)),
                    float(frame["close"].iloc[index + 1]),
                )
            )
    out_dir = repo_root() / "output" / "backtest" / "preds"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"lgbm_{args.tf}_s1.csv"
    with out_path.open("w", encoding="utf-8") as handle:
        handle.write("t,ts,close_t,pred_close,close_next\n")
        for row in rows:
            handle.write(f"{row[0]},{row[1]},{row[2]},{row[3]},{row[4]}\n")
    print(f"candles {path}")
    print(f"wrote {out_path} rows={len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
