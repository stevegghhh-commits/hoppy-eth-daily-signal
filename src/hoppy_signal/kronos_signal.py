"""Optional Kronos-small zero-shot forecast.

Kronos itself is not vendored. Set ``KRONOS_HOME`` to a clone of
https://github.com/shiyu-coder/Kronos and install ``requirements-kronos.txt``.
The first call downloads ``NeoQuasar/Kronos-small`` and
``NeoQuasar/Kronos-Tokenizer-base`` from Hugging Face.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from hoppy_signal.constants import (
    DAY,
    KRONOS_MODEL,
    KRONOS_TEMPERATURE,
    KRONOS_TOKENIZER,
    KRONOS_TOP_P,
    PRICE_COLUMNS,
)


def import_kronos():
    """Import ``Kronos``, ``KronosTokenizer``, and ``KronosPredictor``."""
    home = os.environ.get("KRONOS_HOME", "").strip()
    if home:
        root = Path(home).expanduser().resolve()
        if not (root / "model").is_dir():
            raise ImportError(
                f"KRONOS_HOME={root} has no model package. "
                "Clone https://github.com/shiyu-coder/Kronos and point KRONOS_HOME at that root."
            )
        root_text = str(root)
        if root_text not in sys.path:
            sys.path.insert(0, root_text)
        for name in list(sys.modules):
            if name == "model" or name.startswith("model."):
                del sys.modules[name]
    try:
        from model import Kronos, KronosPredictor, KronosTokenizer
    except ImportError as exc:
        raise ImportError(
            "Kronos is not importable. Clone https://github.com/shiyu-coder/Kronos, "
            "set KRONOS_HOME to that checkout, and install requirements-kronos.txt. "
            "This repository does not vendor Kronos. Pass --no-kronos to skip the vote."
        ) from exc
    if not hasattr(KronosPredictor, "predict_batch"):
        raise ImportError(
            "The imported KronosPredictor has no predict_batch. "
            "Set KRONOS_HOME to the shiyu-coder/Kronos checkout."
        )
    return Kronos, KronosTokenizer, KronosPredictor


def predict_closes(
    frame: pd.DataFrame,
    indices: list[int],
    *,
    runs: int,
    seed: int,
    lookback: int,
    samples: int,
    device: str,
) -> np.ndarray:
    """Return predicted next closes with shape ``(runs, len(indices))``."""
    if runs < 1:
        raise ValueError("--runs must be at least 1")
    if lookback < 2:
        raise ValueError("--lookback must be at least 2")
    import torch

    Kronos, KronosTokenizer, KronosPredictor = import_kronos()
    torch.set_num_threads(os.cpu_count() or 1)
    tokenizer_kwargs = _revision_kwargs("HOPPY_KRONOS_TOKENIZER_REVISION")
    model_kwargs = _revision_kwargs("HOPPY_KRONOS_MODEL_REVISION")
    tokenizer = KronosTokenizer.from_pretrained(KRONOS_TOKENIZER, **tokenizer_kwargs)
    model = Kronos.from_pretrained(KRONOS_MODEL, **model_kwargs)
    tokenizer.eval()
    model.eval()
    predictor = KronosPredictor(model, tokenizer, device=device, max_context=512)
    windows = []
    history_times = []
    future_times = []
    for index in indices:
        start = index - lookback + 1
        if start < 0:
            raise ValueError(f"need {lookback} bars before index {index}, have {index + 1}")
        windows.append(frame.iloc[start : index + 1][PRICE_COLUMNS].reset_index(drop=True))
        history_times.append(frame["timestamps"].iloc[start : index + 1].reset_index(drop=True))
        future_times.append(pd.Series([frame["timestamps"].iloc[index] + pd.Timedelta(seconds=DAY)]))
    collected = []
    for run in range(runs):
        torch.manual_seed(seed + run)
        np.random.seed(seed + run)
        forecasts = predictor.predict_batch(
            windows,
            history_times,
            future_times,
            pred_len=1,
            T=KRONOS_TEMPERATURE,
            top_p=KRONOS_TOP_P,
            sample_count=samples,
            verbose=False,
        )
        collected.append([float(forecast["close"].iloc[0]) for forecast in forecasts])
    return np.asarray(collected, dtype=float)


def _revision_kwargs(env_name: str) -> dict:
    revision = os.environ.get(env_name, "").strip()
    if not revision:
        return {}
    return {"revision": revision}
