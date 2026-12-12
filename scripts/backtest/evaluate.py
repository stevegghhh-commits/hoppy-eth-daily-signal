#!/usr/bin/env python
"""Score prediction files against always-long, SMA20, and a random baseline.

The round trip cost is an assumed 2.90 USD per ETH. It is applied either when
the position flips, or on every bar. This is research accounting, not a broker feed.

Default inputs are the bundled study files, which line up by row index ``t``:
  data/reference/preds/*.csv
  data/sample/eth_1d.csv

Usage:
  python scripts/backtest/evaluate.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hoppy_signal.paths import repo_root  # noqa: E402

COST = 2.9


def metrics(sig, close_t, close_n, ann, cost_mode):
    sig = np.asarray(sig, float)
    change = close_n - close_t
    gross = sig * change
    if cost_mode == "change":
        flips = np.r_[1, (np.diff(sig) != 0).astype(int)]
        net = gross - COST * flips
    else:
        net = gross - COST
    cumulative = np.cumsum(net)
    peak = np.maximum.accumulate(np.r_[0.0, cumulative])[1:]
    drawdown = float((peak - cumulative).max()) if len(cumulative) else 0.0
    sharpe = float(net.mean() / net.std() * np.sqrt(ann)) if net.std() > 0 else 0.0
    n_changes = int((np.r_[1, np.diff(sig) != 0]).sum()) if len(sig) else 0
    return float(net.sum()), drawdown, sharpe, n_changes


def acc_stats(sig, close_t, close_n):
    change = close_n - close_t
    mask = change != 0
    hit = np.sign(change[mask]) == np.sign(np.asarray(sig)[mask])
    correct, n = int(hit.sum()), int(mask.sum())
    up_rate = float((change[mask] > 0).mean())
    test = binomtest(correct, n, 0.5)
    low, high = test.proportion_ci(0.95)
    versus_long = binomtest(correct, n, up_rate, alternative="greater").pvalue
    return correct / n, n, low, high, test.pvalue, versus_long, up_rate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate bundled or regenerated predictions")
    parser.add_argument("--preds", type=Path, default=None)
    parser.add_argument("--candles-1d", type=Path, default=None)
    parser.add_argument("--candles-1h", type=Path, default=None)
    parser.add_argument("--seeds", type=int, default=100)
    args = parser.parse_args(argv)
    root = repo_root()
    pred_dir = args.preds or (root / "data" / "reference" / "preds")
    candles = {
        "1d": args.candles_1d or (root / "data" / "sample" / "eth_1d.csv"),
        "1h": args.candles_1h or (root / "data" / "sample" / "eth_1h.csv"),
    }
    files = sorted(pred_dir.glob("*.csv"))
    if not files:
        print(f"no prediction csv in {pred_dir}", file=sys.stderr)
        return 1
    rows = []
    for path in files:
        name = path.stem
        timeframe = "1h" if "_1h_" in name else "1d"
        stride = int(name.split("_s")[-1])
        preds = pd.read_csv(path).drop_duplicates("t").sort_values("t")
        raw = pd.read_csv(candles[timeframe])
        close = raw["close"].to_numpy()
        sma = pd.Series(close).rolling(20).mean().to_numpy()
        index = preds["t"].to_numpy().astype(int)
        if index.max() + 1 >= len(close):
            raise SystemExit(f"{path} row index does not fit {candles[timeframe]}")
        close_t = close[index]
        close_n = close[index + 1]
        ann = (8760 if timeframe == "1h" else 365) / stride
        label = "Kronos-small 零样本" if name.startswith("kronos") else "LightGBM(qlib风格特征)"
        signals = {
            label: np.where(preds["pred_close"].to_numpy() > close_t, 1, -1),
            "永远做多": np.ones(len(index)),
            "SMA20 规则": np.where(close_t < sma[index], -1, 1),
        }
        for model, sig in signals.items():
            accuracy, n, low, high, p50, p_long, up_rate = acc_stats(sig, close_t, close_n)
            pnl_change, mdd_change, sharpe_change, n_changes = metrics(sig, close_t, close_n, ann, "change")
            pnl_every, mdd_every, sharpe_every, _ = metrics(sig, close_t, close_n, ann, "every")
            rows.append(
                dict(
                    src=name,
                    tf=timeframe,
                    stride=stride,
                    model=model,
                    n=n,
                    acc=accuracy,
                    ci_lo=low,
                    ci_hi=high,
                    p_vs_50=p50,
                    p_vs_long=p_long,
                    up_rate=up_rate,
                    pnl_change=pnl_change,
                    pnl_pct_change=pnl_change / close_t[0] * 100,
                    mdd_change=mdd_change,
                    sharpe_change=sharpe_change,
                    n_changes=n_changes,
                    pnl_every=pnl_every,
                    mdd_every=mdd_every,
                    sharpe_every=sharpe_every,
                    gross=float((sig * (close_n - close_t)).sum()),
                    start=str(pd.to_datetime(raw["ts"].iloc[index[0]], unit="s")),
                    end=str(pd.to_datetime(raw["ts"].iloc[index[-1] + 1], unit="s")),
                    p0=float(close_t[0]),
                )
            )
        acc_l, pc_l, pb_l, mdd_l, sh_l, ch_l = [], [], [], [], [], []
        for seed in range(args.seeds):
            sig = np.random.default_rng(seed).choice([-1, 1], len(index))
            acc_l.append(acc_stats(sig, close_t, close_n)[0])
            pnl_change, mdd_change, sharpe_change, n_changes = metrics(sig, close_t, close_n, ann, "change")
            pc_l.append(pnl_change)
            mdd_l.append(mdd_change)
            sh_l.append(sharpe_change)
            ch_l.append(n_changes)
            pb_l.append(metrics(sig, close_t, close_n, ann, "every")[0])
        rows.append(
            dict(
                src=name,
                tf=timeframe,
                stride=stride,
                model="随机(100种子均值)",
                n=n,
                acc=float(np.mean(acc_l)),
                ci_lo=float(np.percentile(acc_l, 2.5)),
                ci_hi=float(np.percentile(acc_l, 97.5)),
                p_vs_50=np.nan,
                p_vs_long=np.nan,
                up_rate=up_rate,
                pnl_change=float(np.mean(pc_l)),
                pnl_pct_change=float(np.mean(pc_l) / close_t[0] * 100),
                mdd_change=float(np.mean(mdd_l)),
                sharpe_change=float(np.mean(sh_l)),
                n_changes=float(np.mean(ch_l)),
                pnl_every=float(np.mean(pb_l)),
                mdd_every=np.nan,
                sharpe_every=np.nan,
                gross=np.nan,
                start=rows[-1]["start"],
                end=rows[-1]["end"],
                p0=float(close_t[0]),
            )
        )
    result = pd.DataFrame(rows)
    out = root / "output" / "backtest" / "results"
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "results.csv"
    result.to_csv(dest, index=False)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)
    print(result[["src", "tf", "model", "n", "acc", "p_vs_50", "gross", "pnl_change", "pnl_every"]].round(4).to_string())
    print(f"wrote {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
