"""Walk-forward LightGBM next-return model.

The hyperparameters and the 30-day retrain rule match the bundled daily study.
Training rows are strictly older than the chunk start, so the label of the last
training bar (the next close) is already known when that chunk begins.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from hoppy_signal.constants import ANCHOR_TS, LGBM_RETRAIN_DAYS
from hoppy_signal.features import lgbm_features


def make_regressor():
    try:
        import lightgbm as lgb
    except ImportError as exc:
        raise ImportError(
            "lightgbm and scikit-learn are required. From the checkout run "
            "`pip install -e .` or `pip install -r requirements.txt`."
        ) from exc
    return lgb.LGBMRegressor(
        n_estimators=200,
        learning_rate=0.03,
        num_leaves=15,
        min_child_samples=50,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.8,
        reg_lambda=1.0,
        verbose=-1,
        random_state=0,
    )


def training_index(features: pd.DataFrame, labels: pd.Series, t0: int) -> pd.Index:
    """Feature rows whose next-bar label was known before index ``t0``."""
    ready = features.notna().all(axis=1).to_numpy() & labels.notna().to_numpy()
    before = np.asarray(features.index < t0, dtype=bool)
    return features.index[before & ready]


def chunk_start_index(
    timestamps: pd.Series,
    index: int,
    retrain: int = LGBM_RETRAIN_DAYS,
    anchor_ts: int = ANCHOR_TS,
) -> int:
    """Start of the 30-day model that is allowed to score ``index``.

    Bars at or after ``anchor_ts`` form a fixed grid. Bars before the anchor
    (or a series that never reaches it) train a model that ends at ``index``.
    """
    grid = [i for i, ts in enumerate(timestamps.astype("int64")) if int(ts) >= anchor_ts]
    position = {i: place for place, i in enumerate(grid)}
    if index not in position:
        return index
    return grid[(position[index] // retrain) * retrain]


def predict_returns(frame: pd.DataFrame, indices: list[int]) -> dict[int, tuple[float, str]]:
    """Predict the next-bar simple return at each index.

    The second value is the UTC date of the chunk start, when that model was fit.
    """
    if not indices:
        return {}
    features = lgbm_features(frame, timeframe="1d")
    labels = frame["close"].shift(-1) / frame["close"] - 1
    cache: dict[int, tuple[object, str]] = {}
    predicted: dict[int, tuple[float, str]] = {}
    for index in indices:
        start = chunk_start_index(frame["ts"], index)
        if start not in cache:
            rows = training_index(features, labels, start)
            if len(rows) == 0:
                raise RuntimeError(f"no training rows before index {start}")
            model = make_regressor()
            model.fit(features.loc[rows], labels.loc[rows])
            chunk_day = str(pd.Timestamp(frame["timestamps"].iloc[start]).date())
            cache[start] = (model, chunk_day)
        model, chunk_day = cache[start]
        row = features.loc[[index]]
        if bool(row.isna().to_numpy().any()):
            raise RuntimeError(f"features at index {index} contain NaN")
        predicted[index] = (float(model.predict(row)[0]), chunk_day)
    return predicted
