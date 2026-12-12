"""Atomic ``latest.json`` and an append-only ``history.csv``."""

from __future__ import annotations

import csv
import json
import os
import re
import time
from pathlib import Path

_SECRET = re.compile(r"hf_[A-Za-z0-9]+|Bearer\s+\S+", re.IGNORECASE)

HISTORY_FIELDS = [
    "date",
    "timezone",
    "generated_at",
    "last_close_date",
    "target_date",
    "last_close",
    "lgbm_direction",
    "kronos_direction",
    "ma_direction",
    "majority_direction",
    "predicted_close",
    "lgbm_predicted_change_pct",
    "kronos_predicted_close",
    "sma20",
    "data_source",
    "ok",
    "notes",
]


def redact(text: str) -> str:
    """Strip credential-shaped fragments before they reach a log or a JSON file."""
    return _SECRET.sub("[redacted]", text).replace("\n", " ").strip()


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def append_history(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {field: _cell(payload, field) for field in HISTORY_FIELDS}
    exists = path.is_file() and path.stat().st_size > 0
    if exists:
        with path.open(newline="", encoding="utf-8") as handle:
            header = handle.readline().strip().split(",")
        if header != HISTORY_FIELDS:
            archived = path.with_name(f"{path.name}.old-{int(time.time())}")
            os.replace(path, archived)
            exists = False
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HISTORY_FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(row)


def _cell(payload: dict, field: str) -> str:
    if field == "lgbm_predicted_change_pct":
        value = (payload.get("lightgbm") or {}).get("predicted_change_pct")
    elif field == "kronos_predicted_close":
        value = (payload.get("kronos") or {}).get("predicted_close")
    elif field == "sma20":
        value = (payload.get("ma") or {}).get("sma")
    elif field == "data_source":
        value = (payload.get("data") or {}).get("source")
    else:
        value = payload.get(field)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
