#!/usr/bin/env python
"""Zero-shot rolling Kronos backtest. Research only. Kronos is not vendored.

The first run downloads NeoQuasar/Kronos-small and NeoQuasar/Kronos-Tokenizer-base.
Set KRONOS_HOME to a clone of https://github.com/shiyu-coder/Kronos.

Usage:
  python scripts/backtest/kronos_bt.py --tf 1d --model NeoQuasar/Kronos-small
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hoppy_signal.constants import DAY, HOUR, PRICE_COLUMNS  # noqa: E402
from hoppy_signal.kronos_signal import import_kronos  # noqa: E402
from hoppy_signal.paths import repo_root  # noqa: E402


def candle_path(timeframe: str, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser().resolve()
    root = repo_root()
    cache = root / "data" / "cache" / f"eth_{timeframe}.csv"
    sample = root / "data" / "sample" / f"eth_{timeframe}.csv"
    return cache if cache.is_file() else sample


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zero-shot Kronos backtest")
    parser.add_argument("--tf", default="1d", choices=("1d", "1h"))
    parser.add_argument("--stride", type=int, default=1)
    parser.add_argument("--model", default="NeoQuasar/Kronos-small")
    parser.add_argument("--tok", default="NeoQuasar/Kronos-Tokenizer-base")
    parser.add_argument("--lookback", type=int, default=400)
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--test-days", type=int, default=365)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--candles", default=None)
    args = parser.parse_args(argv)

    import torch

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    torch.set_num_threads(os.cpu_count() or 1)
    path = candle_path(args.tf, args.candles)
    frame = pd.read_csv(path)
    frame["timestamps"] = pd.to_datetime(frame["ts"], unit="s")
    bar = HOUR if args.tf == "1h" else DAY
    test_start = int(frame["ts"].iloc[-1]) - args.test_days * 86400
    indices = [
        i
        for i in range(args.lookback - 1, len(frame) - 1)
        if int(frame["ts"].iloc[i]) >= test_start
    ][:: args.stride]
    if args.limit:
        indices = indices[: args.limit]
    Kronos, KronosTokenizer, KronosPredictor = import_kronos()
    tokenizer = KronosTokenizer.from_pretrained(args.tok)
    model = Kronos.from_pretrained(args.model)
    tokenizer.eval()
    model.eval()
    predictor = KronosPredictor(model, tokenizer, device=args.device, max_context=512)
    name = args.model.split("/")[-1]
    out_dir = repo_root() / "output" / "backtest" / "preds"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"kronos_{name}_{args.tf}_s{args.stride}.csv"
    done: set[int] = set()
    if out_path.is_file() and not args.limit:
        done = set(pd.read_csv(out_path)["t"].astype(int))
    indices = [i for i in indices if i not in done]
    new_file = not out_path.is_file() or out_path.stat().st_size == 0
    started = time.time()
    with out_path.open("a", encoding="utf-8") as handle:
        if new_file:
            handle.write("t,ts,close_t,pred_close,close_next\n")
        for start in range(0, len(indices), args.batch):
            batch = indices[start : start + args.batch]
            windows = [frame.iloc[i - args.lookback + 1 : i + 1][PRICE_COLUMNS].reset_index(drop=True) for i in batch]
            history = [frame["timestamps"].iloc[i - args.lookback + 1 : i + 1].reset_index(drop=True) for i in batch]
            future = [pd.Series([frame["timestamps"].iloc[i] + pd.Timedelta(seconds=bar)]) for i in batch]
            forecasts = predictor.predict_batch(
                windows,
                history,
                future,
                pred_len=1,
                T=1.0,
                top_p=0.9,
                sample_count=args.samples,
                verbose=False,
            )
            for index, forecast in zip(batch, forecasts):
                handle.write(
                    f"{index},{int(frame['ts'].iloc[index])},{float(frame['close'].iloc[index])},"
                    f"{float(forecast['close'].iloc[0])},{float(frame['close'].iloc[index + 1])}\n"
                )
            handle.flush()
            done_n = start + len(batch)
            if (start // args.batch) % 10 == 0:
                print(f"{done_n}/{len(indices)} {time.time() - started:.0f}s", flush=True)
    print(f"candles {path}")
    print(f"wrote {out_path} new_rows={len(indices)} {time.time() - started:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
