"""Command line for the daily ETH-USD research signal."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from hoppy_signal import __version__
from hoppy_signal.candles import fetch_timeframe, write_candle_frame
from hoppy_signal.paths import repo_root
from hoppy_signal.pipeline import RunConfig, run
from hoppy_signal.reporting import redact


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            return run(_config(args))
        if args.command == "fetch":
            return _fetch(args)
    except Exception as exc:
        print(f"error: {redact(str(exc))[:300]}", file=sys.stderr)
        return 1
    parser.error(f"unknown command {args.command}")
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hoppy_signal",
        description=(
            "Daily ETH-USD research signal (LightGBM, optional Kronos, 20-day MA). "
            "Not investment advice."
        ),
    )
    parser.add_argument("--version", action="version", version=f"hoppy-eth-daily-signal {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    run_parser = commands.add_parser("run", help="Write output/latest.json and append output/history.csv")
    run_parser.add_argument("--no-kronos", action="store_true", help="Do not load Kronos. LightGBM and the MA still vote.")
    run_parser.add_argument("--offline", action="store_true", help="Do not call Coinbase. Use data/cache, else data/sample.")
    run_parser.add_argument("--hourly", action="store_true", help="Also fetch 1h candles. They are not part of the vote.")
    run_parser.add_argument("--runs", type=int, default=5, help="Seeded Kronos repeats to average (default 5).")
    run_parser.add_argument("--seed", type=int, default=0)
    run_parser.add_argument("--samples", type=int, default=10, help="Kronos sample_count per run (default 10).")
    run_parser.add_argument("--lookback", type=int, default=400)
    run_parser.add_argument("--ma-window", type=int, default=20)
    run_parser.add_argument("--device", default="cpu", help="Kronos device. Default cpu.")
    run_parser.add_argument("--output", type=Path, default=None, help="Directory for latest.json and history.csv.")
    run_parser.add_argument("--data", type=Path, default=None, help="Daily candle CSV instead of Coinbase or the sample.")
    run_parser.add_argument("--check", type=int, default=0, help="Compare the last N reference backtest points.")
    fetch_parser = commands.add_parser("fetch", help="Download public Coinbase ETH-USD candles into data/cache")
    fetch_parser.add_argument("--hourly", action="store_true", help="Also download 1h candles.")
    return parser


def _config(args: argparse.Namespace) -> RunConfig:
    if args.runs < 1 or args.samples < 1 or args.lookback < 2 or args.ma_window < 2 or args.check < 0:
        raise ValueError("runs, samples, lookback, ma-window, and check are out of range")
    return RunConfig(
        offline=args.offline,
        no_kronos=args.no_kronos,
        hourly=args.hourly,
        runs=args.runs,
        seed=args.seed,
        samples=args.samples,
        lookback=args.lookback,
        output_dir=args.output,
        data_path=args.data,
        check=args.check,
        ma_window=args.ma_window,
        device=args.device,
    )


def _fetch(args: argparse.Namespace) -> int:
    cache = repo_root() / "data" / "cache"
    timeframes = ["1d", "1h"] if args.hourly else ["1d"]
    for timeframe in timeframes:
        frame = fetch_timeframe(timeframe)
        path = cache / f"eth_{timeframe}.csv"
        write_candle_frame(path, frame)
        last = frame["timestamps"].iloc[-1].date()
        print(f"wrote {path} bars={len(frame)} last={last}")
    return 0
