# hoppy-eth-daily-signal

Daily ETH-USD research signal for Hoppy. One command reads public Coinbase candles, scores three directions, and writes `output/latest.json`.

**This is research output, not investment advice.** A 365-day backtest on a falling market showed about **52.2%** daily directional accuracy for LightGBM and **51.1%** for Kronos-small. Neither result was reliably better than a coin flip. Do not send orders from this repository. It has no trading client.

Public home: [github.com/stevegghhh-commits/hoppy-eth-daily-signal](https://github.com/stevegghhh-commits/hoppy-eth-daily-signal)

中文说明在 [文末](#中文)。

## What it does

Each run forecasts the next completed Coinbase ETH-USD daily session:

1. **LightGBM** regresses the next-day return from qlib-style Alpha158-like price and volume features. It retrains every 30 daily bars on a grid anchored at 2025-12-11 UTC, and it trains only on labels that were already known. This is not the qlib pipeline. There is no probability.
2. **Kronos-small** is an optional zero-shot forecast (`NeoQuasar/Kronos-small`, lookback 400, 10 samples, averaged over 5 seeds). If Kronos is not installed, or the weights cannot be downloaded, that vote is left empty and the file is still written.
3. **SMA20** votes down when the last close is below the 20-day simple average, and up otherwise. An EMA20/EMA50 trend is stored next to it and does not vote, because it can be mixed.

`majority_direction` is the majority of the votes that were actually cast. A 1–1 split is `tie`.

Hourly candles can be fetched with `--hourly`. They are not part of the vote. The hourly study was wiped out by spread cost. See [docs/BACKTEST.md](docs/BACKTEST.md).

## Install

Python 3.10 or newer. From a clean environment:

```bash
git clone https://github.com/stevegghhh-commits/hoppy-eth-daily-signal.git
cd hoppy-eth-daily-signal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

`.venv/` is gitignored. Do not commit it.

Check the install without touching the network:

```bash
python -m hoppy_signal run --offline --no-kronos --data data/sample/eth_1d.csv
```

That writes `output/latest.json` from the bundled candles (through 2026-12-11). `data.source` will start with `file:`. It is a smoke test, not today's market.

Development and the research scripts:

```bash
python -m pip install -e '.[dev,backtest]'
pytest
```

## How Hoppy should run it every day

Run once a day from the checkout, at **08:05 Asia/Kuala_Lumpur**. That is 00:05 UTC, just after the Coinbase daily candle closes.

```bash
cd /path/to/hoppy-eth-daily-signal
./scripts/run_daily.sh
```

The same entry point is `python -m hoppy_signal run`. After `pip install -e .`, `hoppy-signal run` also works.

Cron, on a host whose clock is Asia/Kuala_Lumpur:

```cron
5 8 * * * cd /path/to/hoppy-eth-daily-signal && ./scripts/run_daily.sh >> output/cron.log 2>&1
```

Then read `output/latest.json`.

- Exit code `0` and `"ok": true` means LightGBM and the moving average ran. `majority_direction` may still be `up`, `down`, or `tie`.
- Exit code `1` means no usable LightGBM decision. A JSON file is still written when the process can, with `"ok": false`. Read `notes`.
- Treat `tie`, a null direction, and `"ok": false` as **no vote**.
- If `data.source` is `sample` or `cache`, the candles were not a fresh Coinbase pull. `last_close_date` may be stale.
- Append each run to `output/history.csv`. Several rows on one calendar date are normal. The current decision is `latest.json`, not the last history row from an older day.
- This repository cannot place a trade. Do not wrap it in an order API.

Useful flags:

| Flag | Effect |
| --- | --- |
| *(none)* | Fetch daily candles from Coinbase. Try Kronos. Fall back to `data/cache` or `data/sample` if Coinbase fails. If Kronos fails, write the file anyway. |
| `--no-kronos` | LightGBM and SMA20 only. |
| `--offline` | Do not call Coinbase. |
| `--hourly` | Also store 1-hour candles. They do not vote. |
| `--data path.csv` | Use this daily file and do not fetch. |
| `--check N` | Compare the last N bundled backtest points. Research only. |
| `--output dir` | Write the JSON and CSV somewhere else. |

`./scripts/run_daily.sh --no-kronos` passes flags through.

If Kronos is installed it is part of the default command. The first successful Kronos run is much slower than LightGBM (CPU, 5 runs, 10 samples). A machine without the weights should still finish, with `kronos_direction` set to `null`.

## What the JSON means

`date` is the **Asia/Kuala_Lumpur** calendar date when the file was written. It is not the same field as the candle dates.

Coinbase daily candles are labeled by their **UTC open**. The candle for UTC date D closes at 00:00 UTC on D+1, which is 08:00 in Kuala Lumpur on D+1.

A run at 2026-12-13 08:05 in Kuala Lumpur (00:05 UTC) has just seen the candle that opened 2026-12-12 UTC close. Then:

| Field | Example | Meaning |
| --- | --- | --- |
| `date` | `2026-12-13` | When Hoppy asked, in Asia/Kuala_Lumpur |
| `last_close_date` | `2026-12-12` | Last completed UTC session |
| `target_date` | `2026-12-13` | UTC session whose close is being forecast. That session closes at 08:00 Kuala Lumpur on the following calendar day |
| `lgbm_direction` | `up` or `down` | LightGBM next close versus the last close. Equal is `down` |
| `kronos_direction` | `up`, `down`, or `null` | Mean of the seeded Kronos paths. `null` if it did not run |
| `ma_direction` | `up` or `down` | `down` only when close is below the 20-day simple average |
| `majority_direction` | `up`, `down`, or `tie` | Majority of the votes that exist |
| `predicted_close` | number or `null` | LightGBM's next close, rounded to 0.01. Kronos's close, when present, is `kronos.predicted_close` |
| `notes` | string | Data source, vote count, and the disclaimer |
| `ok` | `true` or `false` | `true` means LightGBM produced a direction |

`lightgbm.prob_up` is always `null`. The model is a return regressor.

`ma.ema_trend` is the older EMA20/EMA50 label (`up`, `down`, or `mixed`). It is not a fourth vote.

`data.source` is `coinbase`, `cache`, `sample`, or `file:<path>`.

`data.venue` is the public Coinbase Exchange candle endpoint only. There is no account and no order route.

Illustrative shape (not a live call):

```json
{
  "date": "2026-12-13",
  "timezone": "Asia/Kuala_Lumpur",
  "last_close_date": "2026-12-12",
  "target_date": "2026-12-13",
  "last_close": 1500.00,
  "lgbm_direction": "up",
  "kronos_direction": null,
  "ma_direction": "down",
  "majority_direction": "tie",
  "predicted_close": 1508.00,
  "notes": "Research only, not investment advice. ...",
  "ok": true
}
```

## Kronos, and why the weights may not download

Kronos is optional. qlib and FinRL are not installed and are not vendored.

```bash
python -m pip install -r requirements-kronos.txt
git clone https://github.com/shiyu-coder/Kronos.git
export KRONOS_HOME="$PWD/Kronos"
```

Keep the Kronos clone **outside** this repository, or leave it untracked. `/Kronos/` at the repo root is gitignored so a local clone is not committed by accident.

On the first Kronos run, `KronosTokenizer.from_pretrained` and `Kronos.from_pretrained` download:

- `NeoQuasar/Kronos-Tokenizer-base`
- `NeoQuasar/Kronos-small`

from the Hugging Face Hub. The default device is CPU (`--device cpu`).

Blockers:

- The host must reach the Hugging Face Hub. A sandbox that blocks that host leaves `kronos_direction` null. LightGBM and SMA20 still write the file.
- The torch wheel is large. Install it only on the machine that will actually run Kronos.
- Do not set `HF_HUB_OFFLINE=1` until those two repos are already in the local Hugging Face cache. Offline mode then fails closed.
- This project imports Kronos's own classes from `KRONOS_HOME`. It does not use `transformers.AutoModel`. If `from_pretrained` still fails after the code is on `PYTHONPATH` via `KRONOS_HOME`, set `HOPPY_KRONOS_MODEL_REVISION` and `HOPPY_KRONOS_TOKENIZER_REVISION` to revisions that include the model files. The daily file is written either way.
- Five runs by ten samples on CPU can take minutes. `--runs 1` is a quicker smoke test and is not the study setting. The study setting is the default: 5 runs, `sample_count` 10, temperature 1.0, `top_p` 0.9, lookback 400.

`KRONOS_HOME` must be the repository root that contains the `model` package. The CLI device flag is `--device` (default `cpu`).

## Backtest, short version

Full write-up: [docs/BACKTEST.md](docs/BACKTEST.md). Tables and per-bar predictions from the study are in `data/reference/`.

On the last 365 daily bars of a year in which ETH fell about 55%:

- LightGBM daily accuracy **52.2%** (p = 0.43 versus 50%).
- Kronos-small daily accuracy **51.1%** (p = 0.71). It was short on 218 of 365 rows.
- SMA20 daily accuracy **50.8%**, with a similar dollar result to Kronos. The dollar gains lined up with the decline, not with a demonstrated edge.
- One-hour LightGBM accuracy **50.7%**, gross about +1545 USD, and about −7793 USD after a 2.90 USD round-trip spread charged on each flip (about 3220 flips). Kronos on every 8th hour was **50.5%** and the gross result was already negative.

The spread used in that accounting is a flat **2.90 USD per ETH** per round trip. It is not a live quote.

Regenerate the daily LightGBM file from the sample, then score it:

```bash
python scripts/backtest/lgbm_bt.py --tf 1d --candles data/sample/eth_1d.csv
python scripts/backtest/evaluate.py --preds output/backtest/preds --candles-1d data/sample/eth_1d.csv
python scripts/backtest/table.py
```

`table.py` with no arguments reprints the bundled study, including the hourly rows. Those hourly prediction files are not in the repo; regenerating the Kronos hourly sample needs the weights and a long CPU run (`scripts/backtest/kronos_bt.py`).

## Layout

```
src/hoppy_signal/          daily runner (python -m hoppy_signal)
scripts/run_daily.sh       one command for Hoppy
scripts/backtest/          the study scripts, research only
data/sample/               bundled Coinbase ETH-USD candles, for offline runs
data/reference/            study predictions and the results table
data/cache/                live fetches (gitignored)
output/latest.json         today's decision (gitignored)
output/history.csv         append-only log (gitignored)
docs/BACKTEST.md           what the backtest actually found
```

## What is not in this repo

No API keys, no account data, no order client, no virtualenv, and no copy of Kronos, qlib, or FinRL. The only network call in the default run is the public Coinbase Exchange candle URL for `ETH-USD`, plus Hugging Face if Kronos is enabled. Do not add credentials to this tree. It is a public repository.

## 中文

这是给 Hoppy 每天跑的 ETH-USD **研究**信号。一条命令拉取 Coinbase 公开日线，写出 `output/latest.json`。

**这不是投资建议。** 在一段 ETH 大约下跌 55% 的 365 天里，日线方向准确率大约是 LightGBM **52.2%**、Kronos-small **51.1%**，统计上和抛硬币没有可靠差别。不要用这个仓库下单。这里没有交易接口。

### 它做什么

1. **LightGBM**：用类似 qlib Alpha158 的价量特征，回归下一根日线的收益率。每 30 根日线重训一次，重训格子固定在 2025-12-11（UTC）起算，训练只用当时已经知道的标签。这不是 qlib 原管线。没有上涨概率。
2. **Kronos-small**（可选）：零样本，回看 400 根，每次 10 条采样，默认 5 个种子取平均。没装 Kronos，或权重下不来，这一票留空，文件照样写。
3. **20 日简单均线**：收盘低于均线为 `down`，否则为 `up`。EMA20/EMA50 会写进 JSON，但可能是 `mixed`，所以不参与投票。

`majority_direction` 只统计真正投出来的票。1 比 1 是 `tie`。

`--hourly` 可以另存 1 小时线，但不参与投票。小时级别的回测被点差吃掉了，见 [docs/BACKTEST.md](docs/BACKTEST.md)。

### 安装

需要 Python 3.10 及以上。

```bash
git clone https://github.com/stevegghhh-commits/hoppy-eth-daily-signal.git
cd hoppy-eth-daily-signal
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

不要把 `.venv/` 提交进仓库。

不联网的自检（用仓库里的样本，最后一根是 2026-12-11，**不是今天的行情**）：

```bash
python -m hoppy_signal run --offline --no-kronos --data data/sample/eth_1d.csv
```

### Hoppy 每天怎么跑

在 **马来西亚时间 08:05** 跑一次。那时是 UTC 00:05，Coinbase 日线刚刚收完。

```bash
cd /path/to/hoppy-eth-daily-signal
./scripts/run_daily.sh
```

等价命令：`python -m hoppy_signal run`。安装之后也可以用 `hoppy-signal run`。

时钟是马来西亚时间的 crontab：

```cron
5 8 * * * cd /path/to/hoppy-eth-daily-signal && ./scripts/run_daily.sh >> output/cron.log 2>&1
```

然后读 `output/latest.json`。

- 退出码 `0` 且 `"ok": true`：LightGBM 和均线都跑完了。`majority_direction` 仍可能是 `up`、`down` 或 `tie`。
- 退出码 `1`：没有可用的 LightGBM 方向。能写文件时仍会留下 JSON，`"ok": false`，看 `notes`。
- `tie`、空方向、`"ok": false` 都当作 **没有投票**。
- `data.source` 为 `sample` 或 `cache` 时，不是刚从 Coinbase 拉的。先看 `last_close_date`。
- 每次运行会追加 `output/history.csv`。同一天多行是正常的。当前结论以 `latest.json` 为准。
- 这个仓库不能下单。不要在外面接交易接口。

常用参数：不加参数就拉 Coinbase 日线，并尝试 Kronos；Coinbase 失败会退回 `data/cache` 或 `data/sample`；Kronos 失败仍写文件。`--no-kronos` 只留 LightGBM 和 SMA20。`--offline` 不访问 Coinbase。`--hourly` 额外保存小时线。`--data` 指定日线 CSV。`--check N` 对照仓库里的回测预测，只供研究。

### JSON 每个字段

`date` 是写出文件时的 **亚洲/吉隆坡** 日历日期，不是 K 线日期。

Coinbase 日线用 **UTC 开盘时间** 命名。UTC 日期 D 的那根 K 线，在 D 的次日 00:00 UTC 收盘，也就是吉隆坡时间次日 08:00。

例如吉隆坡 2026-12-13 08:05（UTC 00:05）运行：刚收完的是 2026-12-12 UTC 开盘的那根。

| 字段 | 例子 | 含义 |
| --- | --- | --- |
| `date` | `2026-12-13` | Hoppy 问信号的吉隆坡日期 |
| `last_close_date` | `2026-12-12` | 最后一根已经走完的 UTC 日 |
| `target_date` | `2026-12-13` | 正在预测收盘的 UTC 日。这根线要到次日吉隆坡 08:00 才收完 |
| `lgbm_direction` | `up` 或 `down` | LightGBM 预测收盘相对最后收盘。相等算 `down` |
| `kronos_direction` | `up`、`down` 或 `null` | Kronos 多次采样的平均。没跑就是 `null` |
| `ma_direction` | `up` 或 `down` | 收盘低于 20 日均线才是 `down` |
| `majority_direction` | `up`、`down` 或 `tie` | 已投票的多数 |
| `predicted_close` | 数字或 `null` | LightGBM 预测的下一收盘，保留两位小数。Kronos 的收盘在 `kronos.predicted_close` |
| `notes` | 字符串 | 数据来源、票数，以及“不是投资建议” |
| `ok` | `true` 或 `false` | `true` 表示 LightGBM 给出了方向 |

`lightgbm.prob_up` 永远是 `null`。`ma.ema_trend` 是旧的 EMA 参考（`up` / `down` / `mixed`），不参与表决。`data.source` 为 `coinbase`、`cache`、`sample` 或 `file:<路径>`。`data.venue` 只是 Coinbase 公开行情，没有账户。

上面英文部分里的 JSON 是结构示例，不是一次真实预测。

### Kronos 权重下不来时

Kronos 可选。qlib 和 FinRL 不安装，也不把源码放进这个仓库。

```bash
python -m pip install -r requirements-kronos.txt
git clone https://github.com/shiyu-coder/Kronos.git
export KRONOS_HOME="$PWD/Kronos"
```

克隆放在本仓库外面，或留在未跟踪状态。仓库根目录下的 `/Kronos/` 已被忽略，避免误提交。

第一次跑 Kronos 时会从 Hugging Face 下载：

- `NeoQuasar/Kronos-Tokenizer-base`
- `NeoQuasar/Kronos-small`

默认用 CPU。

下不来的常见原因：

- 机器访问不了 Hugging Face。这时 `kronos_direction` 为 `null`，LightGBM 和均线仍会写文件。
- torch 安装包很大，只在真正要跑 Kronos 的机器上装。
- 权重还没进本地缓存时，不要设 `HF_HUB_OFFLINE=1`，否则会直接失败。
- 本仓库通过 `KRONOS_HOME` 使用 Kronos 自己的类，不用 `transformers.AutoModel`。如果代码已经在路径上但 `from_pretrained` 仍然失败，可以设 `HOPPY_KRONOS_MODEL_REVISION` 和 `HOPPY_KRONOS_TOKENIZER_REVISION`。无论成败，日线文件都会写出来。
- CPU 上 5 次运行、每次 10 条采样，可能要几分钟。`--runs 1` 只适合冒烟，和回测设定不同。回测设定就是默认值：5 次、`sample_count` 10、温度 1.0、`top_p` 0.9、回看 400。

### 回测短结论

详细表格在 [docs/BACKTEST.md](docs/BACKTEST.md)，原始结果在 `data/reference/`。

在 ETH 大约跌了 55% 的那 365 根日线上：LightGBM 方向准确率 **52.2%**（相对 50% 的 p = 0.43），Kronos-small **51.1%**（p = 0.71，365 行里 218 次看空）。SMA20 是 **50.8%**，账面和 Kronos 接近。日线赚钱和“年份在跌、信号偏空”绑在一起，不能当成边沿。

1 小时 LightGBM 准确率 **50.7%**，毛收益大约 +1545 美元，按每次换向 2.90 美元往返成本、大约 3220 次换向，净收益大约 −7793 美元。Kronos 每 8 根抽 1 根是 **50.5%**，毛收益已经是负的。所以每天的表决不用小时模型。

这里的 2.90 美元是回测里假设的往返成本，不是实时报价。

### 目录

`src/hoppy_signal/` 是每日程序。`scripts/run_daily.sh` 是 Hoppy 的一条命令。`scripts/backtest/` 是研究脚本。`data/sample/` 是离线用的 Coinbase 历史 K 线。`data/reference/` 是当时的预测和结果表。`data/cache/` 和 `output/` 不进 git。

这个仓库没有密钥、没有账户数据、没有下单客户端、没有虚拟环境，也没有 Kronos、qlib、FinRL 的源码。默认运行只会请求 Coinbase 的公开 ETH-USD K 线；启用 Kronos 时才会再访问 Hugging Face。这是公开仓库，不要把凭证加进来。
