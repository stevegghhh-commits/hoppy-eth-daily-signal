# ETH-USD backtest summary

Research only. These numbers are the bundled study in `data/reference/results/results.csv`. They are not a promise about the next session. The daily runner is the same LightGBM and the same Kronos-small setup; it does not place orders.

The test window is the last 365 days of the sample, ending 2026-12-11. ETH-USD fell from about 3237 to about 1450, roughly −55%. One down year, one market.

Assumed round-trip spread: **2.90 USD per ETH**. Two accountings: charge when the position flips, or charge on every bar. No overnight financing and no extra slippage. Live fills would be worse. Percent is net PnL divided by the ETH price at the start of the test. Sharpe is an annualized per-bar figure.

Directional accuracy below is the share of non-flat bars where the sign of the predicted move matched the sign of the realized move. `p (vs 50%)` is a two-sided binomial test against a coin flip.

## Daily bars, all 364 scored sessions

| Model | Accuracy | 95% CI | p vs 50% | Gross USD | Net USD, cost on flip | Net USD, cost every bar |
| --- | --- | --- | --- | --- | --- | --- |
| Kronos-small, zero-shot | 51.1% | 45.8–56.3% | 0.71 | 1423 | 1060 | 364 |
| Always long | 49.5% | 44.2–54.7% | 0.88 | −1788 | −1791 | −2847 |
| SMA20 (short when close is below the average) | 50.8% | 45.6–56.1% | 0.79 | 1357 | 1247 | 298 |
| Random, mean of 100 seeds | 49.8% | 45.3–54.3% | — | — | −707 | −1236 |
| LightGBM, Alpha158-like features | 52.2% | 46.9–57.4% | 0.43 | 2085 | 1700 | 1027 |

Kronos-small was short on 218 of 365 prediction rows and long on 147. LightGBM was long on 210 and short on 155. One row was a flat close-to-close, so the accuracy denominator is 364.

The positive daily dollar results showed up on a year when ETH fell by about half. A short-leaning rule collects that move. SMA20 made a similar net (1247 USD on flips) to Kronos (1060 USD). That is not evidence of a forecast the next up year would keep.

## One-hour bars

Kronos-small on every hour was too slow for a full pass (about 0.73 seconds per bar on CPU), so the study scored every 8th bar: 1094 points, accuracy **50.5%** (95% CI 47.5–53.6%, p = 0.74). Gross PnL was already negative (−206 USD). Because the skipped hours are flat in that sample, each scored bar is its own round trip, and the every-bar cost column is the one that applies: about **−3382 USD**.

LightGBM on all 8751 hourly bars: accuracy **50.7%** (p = 0.17), gross **+1545 USD**, about 3220 position flips, net **−7793 USD** after the flip cost and about **−23859 USD** if every bar pays the spread. The 2.90 USD spread is larger than the model's hourly edge.

## What the study concluded

1. Kronos-small zero-shot did not show a reliable direction. Daily 51.1% (p = 0.71) and 1-hour 50.5% (p = 0.74). Both confidence intervals cover 50%.
2. LightGBM daily was 52.2% (p = 0.43). Same conclusion: not distinguishable from chance on this sample.
3. The daily dollar gains came with the down year and a short bias. They are not a reason to trade.
4. At one hour, spread cost removes the gross result. The daily job does not vote with the hourly model. `--hourly` only stores candles.

qlib's native data stack and FinRL were not run. The LightGBM features are Alpha158-like price and volume columns for a single asset, retrained every 30 daily bars (every 168 hourly bars), using only labels that were already known.

## Limits

- One year, one pair, one regime. 364 daily points can rule out a large edge and cannot confirm a small one.
- Kronos was zero-shot, small only, and the hourly pass was a 1-in-8 sample. No fine-tune.
- The cost model is a flat 2.90 USD. It ignores financing, missed fills, and spreads that widen when the market moves.

## 中文摘要

这是研究记录，不是对下一天的承诺。样本是截至 2026-12-11 的最近 365 天，ETH-USD 大约从 3237 跌到 1450（约 −55%）。成本按每 ETH 往返 2.90 美元估算，分“换向才收费”和“每根都收费”。没有隔夜费，也没有额外滑点。

日线：Kronos-small 零样本方向准确率 51.1%（p = 0.71），LightGBM 52.2%（p = 0.43），区间都盖住 50%。Kronos 365 行里 218 次看空、147 次看多。日线账面盈利和“价格在跌、信号偏空”是一起出现的，SMA20 的净结果和 Kronos 接近，不能当成预测能力。

1 小时：Kronos 每 8 根抽 1 根，准确率 50.5%，毛收益已是负的。LightGBM 全样本准确率 50.7%，毛收益约 +1545 美元，换向约 3220 次，扣点差后约 −7793 美元。点差比 1 小时里的优势大。所以每日投票不用 1 小时模型。

结论：这些模型不适合作为 ETH 短线的下单依据，尤其不是 1 小时级别。只测了一年、一个品种、一段下跌行情。Kronos 没有微调，1 小时还是抽样。实盘只会更差。
