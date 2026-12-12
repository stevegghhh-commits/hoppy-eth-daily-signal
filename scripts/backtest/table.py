#!/usr/bin/env python
"""Reprint the study table from results.csv.

Default input is the bundled study: data/reference/results/results.csv.
The 1h Kronos rows in that file came from a 1-in-8 sample that is not re-shipped
as a prediction csv. Regenerated scores land in output/backtest/results/.

Usage:
  python scripts/backtest/table.py
  python scripts/backtest/table.py --results output/backtest/results/results.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from hoppy_signal.paths import repo_root  # noqa: E402


def _fmt(value, digits=1):
    if pd.isna(value):
        return "—"
    return f"{value:.{digits}f}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Format backtest results as a markdown table")
    parser.add_argument("--results", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    path = args.results or (repo_root() / "data" / "reference" / "results" / "results.csv")
    frame = pd.read_csv(path)
    selected = []
    for src in (
        "kronos_Kronos-small_1d_s1",
        "lgbm_1d_s1",
        "kronos_Kronos-small_1h_s8",
        "lgbm_1h_s1",
    ):
        block = frame[frame["src"] == src]
        if src == "lgbm_1d_s1":
            block = block[block["model"].str.startswith("LightGBM")]
        if len(block):
            selected.append(block)
    if not selected:
        print(f"no known rows in {path}", file=sys.stderr)
        return 1
    table = pd.concat(selected)
    lines = [
        "| 周期/样本 | 模型 | 样本数 | 方向准确率 | 95%CI | p(vs50%) | p(胜过永远做多) | 毛收益$ | 净收益$(换向收费) | 净% | 最大回撤$ | Sharpe | 净收益$(每根收费) |",
        "|" + "---|" * 13,
    ]
    for _, row in table.iterrows():
        if row.tf == "1d":
            window = "日线 全365天"
        elif int(row.stride) == 8:
            window = "1h 每8根抽1"
        else:
            window = "1h 全部"
        lines.append(
            f"| {window} | {row.model} | {int(row.n)} | {row.acc * 100:.1f}% | "
            f"{row.ci_lo * 100:.1f}–{row.ci_hi * 100:.1f}% | {_fmt(row.p_vs_50, 2)} | "
            f"{_fmt(row.p_vs_long, 2)} | {_fmt(row.gross, 0)} | {_fmt(row.pnl_change, 0)} | "
            f"{_fmt(row.pnl_pct_change, 1)}% | {_fmt(row.mdd_change, 0)} | {_fmt(row.sharpe_change, 2)} | "
            f"{_fmt(row.pnl_every, 0)} |"
        )
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
