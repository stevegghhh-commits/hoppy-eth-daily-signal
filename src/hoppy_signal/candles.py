"""Coinbase public ETH-USD candles, plus the bundled offline sample."""

from __future__ import annotations

import json
import time
import urllib.request
import datetime as dt
from pathlib import Path

import pandas as pd

from hoppy_signal.constants import COINBASE_CANDLES, DAY, HOUR, MIN_DAILY_BARS, USER_AGENT
from hoppy_signal.paths import repo_root
from hoppy_signal.reporting import redact

# Coinbase candle arrays are [time, low, high, open, close, volume].
_CANDLE_WIDTH = 6


def drop_incomplete(rows: list[dict], granularity: int, now: float) -> list[dict]:
    """Drop the bar that has not closed yet. ``ts`` is the bar open time."""
    return [row for row in rows if int(row["ts"]) + granularity <= now]


def daily_gap_warning(timestamps: pd.Series) -> str | None:
    if len(timestamps) < 2:
        return None
    gaps = timestamps.astype("int64").to_numpy()
    gaps = gaps[1:] - gaps[:-1]
    bad = int((gaps != DAY).sum())
    if bad:
        return f"{bad} unexpected gaps in daily candles (expected {DAY}-second spacing)."
    return None


def load_candle_frame(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    return _normalize(frame)


def write_candle_frame(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = frame[["ts", "open", "high", "low", "close", "volume"]].copy()
    out["ts"] = out["ts"].astype("int64")
    out.to_csv(path, index=False)


def fetch_timeframe(timeframe: str) -> pd.DataFrame:
    """Download completed ETH-USD candles from the Coinbase Exchange public API."""
    now = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    if timeframe == "1d":
        granularity = DAY
        end = now.replace(hour=0, minute=0)
        start = end - dt.timedelta(days=365 * 6)
    elif timeframe == "1h":
        granularity = HOUR
        end = now.replace(minute=0)
        start = end - dt.timedelta(days=365 + 60)
    else:
        raise ValueError(f"unsupported timeframe {timeframe}")
    final = end + dt.timedelta(seconds=granularity)
    rows = fetch_pages(granularity, start, final)
    rows = drop_incomplete(rows, granularity, time.time())
    return _normalize(pd.DataFrame(rows))


def fetch_pages(granularity: int, start: dt.datetime, final: dt.datetime) -> list[dict]:
    """Page through candles. Coinbase returns at most 300 buckets per request."""
    rows: dict[int, dict] = {}
    cur = start
    step = dt.timedelta(seconds=granularity * 299)
    while cur < final:
        nxt = min(cur + step, final)
        url = f"{COINBASE_CANDLES}?granularity={granularity}&start={cur.isoformat()}&end={nxt.isoformat()}"
        payload = _get_json(url)
        for item in payload:
            parsed = _parse_candle(item)
            if parsed is not None:
                rows[parsed["ts"]] = parsed
        cur = nxt
        if cur < final:
            time.sleep(0.35)
    return [rows[key] for key in sorted(rows)]


def load_series(timeframe: str, *, offline: bool, explicit: Path | None = None) -> tuple[pd.DataFrame, str]:
    """Load candles from a file, Coinbase, the local cache, or the bundled sample.

    Live fetch is attempted unless ``offline`` is set or ``explicit`` is a file.
    A failed live fetch falls back to ``data/cache`` and then ``data/sample``.
    """
    if explicit is not None:
        path = explicit.expanduser().resolve()
        return load_candle_frame(path), f"file:{path}"
    cache = repo_root() / "data" / "cache" / f"eth_{timeframe}.csv"
    sample = repo_root() / "data" / "sample" / f"eth_{timeframe}.csv"
    if not offline:
        try:
            frame = fetch_timeframe(timeframe)
            minimum = MIN_DAILY_BARS if timeframe == "1d" else 24
            if len(frame) < minimum:
                raise RuntimeError(f"only {len(frame)} completed {timeframe} bars")
            write_candle_frame(cache, frame)
            return frame, "coinbase"
        except Exception as exc:
            import sys

            print(
                f"WARNING: Coinbase {timeframe} fetch failed ({redact(str(exc))[:300]}). Using local candles.",
                file=sys.stderr,
            )
    if cache.is_file():
        return load_candle_frame(cache), "cache"
    if sample.is_file():
        return load_candle_frame(sample), "sample"
    raise FileNotFoundError(
        f"No {timeframe} candles. The Coinbase fetch failed and neither "
        f"{cache} nor {sample} exists."
    )


def _parse_candle(item: object) -> dict | None:
    if not isinstance(item, (list, tuple)) or len(item) < _CANDLE_WIDTH:
        return None
    opened, low, high, open_, close, volume = item[:_CANDLE_WIDTH]
    return {
        "ts": int(opened),
        "open": float(open_),
        "high": float(high),
        "low": float(low),
        "close": float(close),
        "volume": float(volume),
    }


def _get_json(url: str) -> list:
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if isinstance(payload, dict):
                message = redact(str(payload.get("message") or "Coinbase returned an error"))[:200]
                raise RuntimeError(message)
            if not isinstance(payload, list):
                raise RuntimeError("Coinbase returned an unexpected payload")
            return payload
        except Exception as exc:
            last_error = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Coinbase fetch failed: {redact(str(last_error))[:300]}")


def _normalize(frame: pd.DataFrame) -> pd.DataFrame:
    required = ["ts", "open", "high", "low", "close", "volume"]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"candle frame is missing columns {missing}")
    out = frame[required].copy()
    out["ts"] = out["ts"].astype("int64")
    for column in required[1:]:
        out[column] = out[column].astype("float64")
    out = out.sort_values("ts").drop_duplicates("ts", keep="last").reset_index(drop=True)
    out["timestamps"] = pd.to_datetime(out["ts"], unit="s")
    return out
