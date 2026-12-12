#!/usr/bin/env python
"""Download ETH-USD candles into data/cache using the public Coinbase API.

Usage:
  python scripts/backtest/fetch_data.py
  python scripts/backtest/fetch_data.py --daily-only
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hoppy_signal.candles import fetch_timeframe, write_candle_frame  # noqa: E402
from hoppy_signal.paths import repo_root  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch public Coinbase ETH-USD candles")
    parser.add_argument("--daily-only", action="store_true")
    args = parser.parse_args(argv)
    timeframes = ["1d"] if args.daily_only else ["1d", "1h"]
    cache = repo_root() / "data" / "cache"
    for timeframe in timeframes:
        frame = fetch_timeframe(timeframe)
        path = cache / f"eth_{timeframe}.csv"
        write_candle_frame(path, frame)
        print(
            timeframe,
            len(frame),
            frame["timestamps"].iloc[0],
            frame["timestamps"].iloc[-1],
            path,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
