"""Build the daily decision file."""

from __future__ import annotations

import datetime as dt
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from hoppy_signal.candles import daily_gap_warning, load_series
from hoppy_signal.constants import (
    DISCLAIMER,
    KRONOS_MODEL_NOTE,
    KRONOS_RUNS,
    KRONOS_SAMPLES,
    LGBM_MODEL_NOTE,
    LOOKBACK,
    MA_WINDOW,
    MIN_DAILY_BARS,
    kuala_lumpur,
)
from hoppy_signal.kronos_signal import predict_closes
from hoppy_signal.lgbm_signal import predict_returns
from hoppy_signal.ma_signal import ema_trend, sma_direction
from hoppy_signal.paths import repo_root
from hoppy_signal.reporting import append_history, redact, write_json
from hoppy_signal.vote import direction, majority


@dataclass
class RunConfig:
    offline: bool = False
    no_kronos: bool = False
    hourly: bool = False
    runs: int = KRONOS_RUNS
    seed: int = 0
    samples: int = KRONOS_SAMPLES
    lookback: int = LOOKBACK
    output_dir: Path | None = None
    data_path: Path | None = None
    check: int = 0
    ma_window: int = MA_WINDOW
    device: str = "cpu"


def run(config: RunConfig) -> int:
    started = time.time()
    try:
        payload = build_payload(config, started)
    except Exception as exc:
        traceback.print_exc()
        payload = error_payload(exc, started)
    out_dir = _output_dir(config.output_dir)
    path = out_dir / "latest.json"
    write_json(path, payload)
    append_history(out_dir / "history.csv", payload)
    print(
        f"wrote {path} date={payload.get('date')} majority={payload.get('majority_direction')} "
        f"lgbm={payload.get('lgbm_direction')} kronos={payload.get('kronos_direction')} "
        f"ma={payload.get('ma_direction')} predicted_close={payload.get('predicted_close')} "
        f"source={(payload.get('data') or {}).get('source')}"
    )
    return 0 if payload.get("ok") else 1


def build_payload(config: RunConfig, started: float) -> dict:
    frame, source = load_series("1d", offline=config.offline, explicit=config.data_path)
    if len(frame) < MIN_DAILY_BARS:
        raise RuntimeError(f"only {len(frame)} daily bars; need at least {MIN_DAILY_BARS}")
    gap = daily_gap_warning(frame["ts"])
    if gap:
        print(f"WARNING: {gap}", file=sys.stderr)
    last = len(frame) - 1
    last_close = float(frame["close"].iloc[last])
    last_close_date = str(pd.Timestamp(frame["timestamps"].iloc[last]).date())
    target_date = str(pd.Timestamp(frame["timestamps"].iloc[last]).date() + dt.timedelta(days=1))
    check_points = _reference_points(frame, config.check, last) if config.check else []
    indices = check_points + [last]

    forecasts = predict_returns(frame, indices)
    returned, chunk_day = forecasts[last]
    lgbm_close = last_close * (1.0 + returned)
    lgbm_dir = direction(lgbm_close, last_close)

    ma_dir, sma = sma_direction(frame["close"], config.ma_window)
    ema_name, ema20, ema50 = ema_trend(frame["close"])

    hourly_bars, hourly_source = _hourly(config)
    kronos_dir, kronos_block, kronos_matrix = _kronos(config, frame, indices, last, last_close)

    label, ups, downs = majority([lgbm_dir, kronos_dir, ma_dir])
    participants = [
        name
        for name, vote in (("lgbm", lgbm_dir), ("kronos", kronos_dir), ("ma", ma_dir))
        if vote in ("up", "down")
    ]
    now = dt.datetime.now(kuala_lumpur()).replace(microsecond=0)
    notes = _notes(
        source=source,
        bars=len(frame),
        last_close_date=last_close_date,
        target_date=target_date,
        lgbm_dir=lgbm_dir,
        kronos_dir=kronos_dir,
        ma_dir=ma_dir,
        label=label,
        ups=ups,
        downs=downs,
        kronos_error=kronos_block.get("error"),
        gap=gap,
        hourly_bars=hourly_bars,
        ma_window=config.ma_window,
    )
    payload = {
        "schema_version": 1,
        "date": now.date().isoformat(),
        "timezone": "Asia/Kuala_Lumpur",
        "generated_at": now.isoformat(),
        "last_close_date": last_close_date,
        "target_date": target_date,
        "last_close": _round(last_close),
        "lgbm_direction": lgbm_dir,
        "kronos_direction": kronos_dir,
        "ma_direction": ma_dir,
        "majority_direction": label,
        "predicted_close": _round(lgbm_close),
        "notes": notes,
        "ok": True,
        "votes": {"up": ups, "down": downs, "participants": participants},
        "lightgbm": {
            "direction": lgbm_dir,
            "predicted_close": _round(lgbm_close),
            "predicted_change_pct": round(returned * 100.0, 3),
            "prob_up": None,
            "model": LGBM_MODEL_NOTE,
            "model_trained_at_chunk_start": chunk_day,
        },
        "kronos": kronos_block,
        "ma": {
            "direction": ma_dir,
            "window": config.ma_window,
            "sma": _round(sma),
            "rule": "down if close < SMA else up",
            "ema20": _round(ema20),
            "ema50": _round(ema50),
            "ema_trend": ema_name,
            "ema_rule": (
                "up only if close > EMA20 > EMA50; down only if close < EMA20 < EMA50; "
                "otherwise mixed. The EMA trend is recorded and does not vote."
            ),
        },
        "data": {
            "source": source,
            "daily_bars": int(len(frame)),
            "hourly_bars": hourly_bars,
            "hourly_source": hourly_source,
            "product": "ETH-USD",
            "venue": "Coinbase Exchange public candles",
            "gap_warning": gap,
        },
        "runtime_sec": round(time.time() - started, 1),
    }
    if config.check:
        payload["check_vs_reference"] = _check_block(frame, check_points, forecasts, kronos_matrix)
    return payload


def error_payload(exc: BaseException, started: float) -> dict:
    now = dt.datetime.now(kuala_lumpur()).replace(microsecond=0)
    message = redact(f"{type(exc).__name__}: {exc}")[:300]
    return {
        "schema_version": 1,
        "date": now.date().isoformat(),
        "timezone": "Asia/Kuala_Lumpur",
        "generated_at": now.isoformat(),
        "last_close_date": None,
        "target_date": None,
        "last_close": None,
        "lgbm_direction": None,
        "kronos_direction": None,
        "ma_direction": None,
        "majority_direction": None,
        "predicted_close": None,
        "notes": f"{DISCLAIMER} No decision was produced. {message}",
        "ok": False,
        "votes": {"up": 0, "down": 0, "participants": []},
        "lightgbm": None,
        "kronos": {"direction": None, "skipped": True, "error": message, "model": KRONOS_MODEL_NOTE},
        "ma": None,
        "data": {"source": None, "daily_bars": None, "hourly_bars": None, "product": "ETH-USD"},
        "runtime_sec": round(time.time() - started, 1),
    }


def _kronos(config: RunConfig, frame, indices, last, last_close):
    block = {
        "direction": None,
        "predicted_close": None,
        "predicted_change_pct": None,
        "per_run_predicted_close": None,
        "run_agreement": None,
        "model": KRONOS_MODEL_NOTE,
        "skipped": False,
        "error": None,
    }
    if config.no_kronos:
        block["skipped"] = True
        block["error"] = "skipped (--no-kronos)"
        return None, block, None
    if len(frame) < config.lookback:
        block["skipped"] = True
        block["error"] = f"need {config.lookback} daily bars for Kronos, have {len(frame)}"
        return None, block, None
    try:
        matrix = predict_closes(
            frame,
            indices,
            runs=config.runs,
            seed=config.seed,
            lookback=config.lookback,
            samples=config.samples,
            device=config.device,
        )
    except Exception as exc:
        if not isinstance(exc, ImportError):
            traceback.print_exc()
        block["skipped"] = True
        block["error"] = redact(f"{type(exc).__name__}: {exc}")[:300]
        print(f"WARNING: Kronos did not vote ({block['error']}).", file=sys.stderr)
        return None, block, None
    runs = matrix[:, -1]
    mean_close = float(runs.mean())
    agree = int(sum((value > last_close) == (mean_close > last_close) for value in runs))
    kronos_dir = direction(mean_close, last_close)
    block.update(
        direction=kronos_dir,
        predicted_close=_round(mean_close),
        predicted_change_pct=round((mean_close / last_close - 1.0) * 100.0, 3),
        per_run_predicted_close=[_round(float(value)) for value in runs],
        run_agreement=f"{agree}/{config.runs}",
        skipped=False,
        error=None,
    )
    return kronos_dir, block, matrix


def _hourly(config: RunConfig) -> tuple[int | None, str | None]:
    if not config.hourly:
        return None, None
    try:
        frame, source = load_series("1h", offline=config.offline, explicit=None)
    except Exception as exc:
        message = redact(str(exc))[:200]
        print(f"WARNING: hourly candles unavailable ({message}).", file=sys.stderr)
        return None, f"unavailable: {message}"
    return int(len(frame)), source


def _reference_points(frame, count: int, last: int) -> list[int]:
    path = repo_root() / "data" / "reference" / "preds" / "lgbm_1d_s1.csv"
    if count <= 0 or not path.is_file():
        return []
    reference = pd.read_csv(path)
    lookup = {int(ts): index for index, ts in enumerate(frame["ts"])}
    points = []
    for ts in reference["ts"].tail(count):
        index = lookup.get(int(ts))
        if index is not None and index != last:
            points.append(index)
    return points


def _check_block(frame, points, forecasts, matrix) -> list[dict]:
    root = repo_root() / "data" / "reference" / "preds"
    lgbm_path = root / "lgbm_1d_s1.csv"
    kronos_path = root / "kronos_Kronos-small_1d_s1.csv"
    if not lgbm_path.is_file():
        return [{"skipped": "reference predictions are not in this checkout"}]
    lgbm_ref = pd.read_csv(lgbm_path)
    kronos_ref = pd.read_csv(kronos_path) if kronos_path.is_file() else None
    rows = []
    for place, index in enumerate(points):
        ts = int(frame["ts"].iloc[index])
        close_t = float(frame["close"].iloc[index])
        row = {
            "close_date": str(pd.Timestamp(frame["timestamps"].iloc[index]).date()),
            "ts": ts,
            "close_t": _round(close_t),
        }
        matched = lgbm_ref[lgbm_ref["ts"] == ts]
        if len(matched):
            reference_close = float(matched["pred_close"].iloc[0])
            reference_spot = float(matched["close_t"].iloc[0])
            ours = close_t * (1.0 + forecasts[index][0])
            row.update(
                lgbm_reference_pred=_round(reference_close, 4),
                lgbm_ours_pred=_round(ours, 4),
                lgbm_dir_same=direction(reference_close, reference_spot) == direction(ours, close_t),
            )
        if matrix is not None and kronos_ref is not None:
            matched = kronos_ref[kronos_ref["ts"] == ts]
            if len(matched):
                reference_close = float(matched["pred_close"].iloc[0])
                reference_spot = float(matched["close_t"].iloc[0])
                ours = float(matrix[:, place].mean())
                row.update(
                    kronos_reference_pred=_round(reference_close),
                    kronos_ours_mean=_round(ours),
                    kronos_dir_same=direction(reference_close, reference_spot) == direction(ours, close_t),
                )
        rows.append(row)
    return rows


def _notes(**parts) -> str:
    kronos_text = parts["kronos_dir"] or "did not vote"
    if parts["kronos_error"] and parts["kronos_dir"] is None:
        kronos_text = f"did not vote ({parts['kronos_error']})"
    sentences = [
        DISCLAIMER,
        (
            f"date is the Asia/Kuala_Lumpur calendar date of this run. "
            f"last_close_date {parts['last_close_date']} is the last completed "
            f"Coinbase ETH-USD UTC session. target_date {parts['target_date']} is the "
            f"UTC session whose close is being forecast."
        ),
        f"Candles: {parts['source']}, {parts['bars']} daily bars.",
        (
            f"Votes: LightGBM {parts['lgbm_dir']}, Kronos {kronos_text}, "
            f"SMA{parts['ma_window']} {parts['ma_dir']}. Majority {parts['label']} from "
            f"{parts['ups']} up and {parts['downs']} down."
        ),
        "predicted_close is the LightGBM next close. There is no probability.",
        "A tie or a missing Kronos vote is not a trade signal.",
    ]
    if parts["source"] in ("sample", "cache"):
        sentences.append(
            f"data.source is {parts['source']}: the candles were not fetched live just now. "
            "Read last_close_date before treating the file as the current session."
        )
    if parts["hourly_bars"] is not None:
        sentences.append(
            f"Hourly candles were fetched ({parts['hourly_bars']} bars) and are not part of the vote. "
            "The hourly study lost its gross result to spread cost."
        )
    if parts["gap"]:
        sentences.append(parts["gap"])
    return " ".join(sentences)


def _output_dir(path: Path | None) -> Path:
    if path is None:
        return repo_root() / "output"
    return Path(path).expanduser().resolve()


def _round(value: float, digits: int = 2):
    return round(float(value), digits)
