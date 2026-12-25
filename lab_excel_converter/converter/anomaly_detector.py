"""Anomaly detection module reusing the trained IsolationForest model and meteorological checks."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from converter.validator import PHYSICAL_RANGES, parse_timestamps

logger = logging.getLogger(__name__)


@dataclass
class AnomalyReport:
    """Summary of missing values, duplicate timestamps, and detected anomalies."""

    total_rows: int
    missing_value_count: int
    duplicate_timestamp_count: int
    anomaly_count: int
    model_used: str
    model_loaded: bool
    anomaly_row_indices: list[int] = field(default_factory=list)
    feature_anomalies: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def detect_anomalies(
    raw_df: pd.DataFrame,
    mapped_df: pd.DataFrame,
    model_path: Path,
    features_path: Path,
) -> AnomalyReport:
    """
    Detect anomalous observations using the existing IsolationForest model when
    feature columns align, supplemented by IQR & physical-range checks.
    """
    total_rows = len(mapped_df)
    missing_tokens = {"", "--", "---", "na", "n/a", "nan", "null"}

    # Count missing values across mapped meteorological columns
    met_cols = [
        c for c in (
            "temperature", "humidity", "pressure", "wind_speed",
            "wind_direction", "rainfall", "solar_radiation",
        )
        if c in mapped_df.columns
    ]
    missing_count = 0
    for col in met_cols:
        s = mapped_df[col]
        is_missing = s.isna() | s.astype(str).str.strip().str.lower().isin(missing_tokens)
        missing_count += int(is_missing.sum())

    # Count duplicate timestamps
    ts = parse_timestamps(mapped_df)
    valid_ts = ts.dropna()
    dup_ts_count = int(valid_ts.duplicated().sum()) if not valid_ts.empty else 0

    model_loaded = False
    model_used = "IQR + Physical Range"
    if_anomaly_indices: set[int] = set()
    notes: list[str] = []

    if model_path.exists() and features_path.exists():
        try:
            model = joblib.load(model_path)
            meta = json.loads(features_path.read_text(encoding="utf-8"))
            expected_features: list[str] = meta.get("features", [])
            model_loaded = True

            # Build feature matrix aligned to trained feature names when present in raw_df
            overlap = [f for f in expected_features if f in raw_df.columns]
            if expected_features and len(overlap) == len(expected_features):
                feat_df = raw_df[expected_features].apply(pd.to_numeric, errors="coerce")
                medians = feat_df.median(numeric_only=True).fillna(0.0)
                feat_df = feat_df.fillna(medians)
                preds = model.predict(feat_df)
                if_anomaly_indices = {int(i) for i in np.where(preds == -1)[0]}
                model_used = f"IsolationForest ({len(expected_features)} features)"
            else:
                notes.append(
                    f"IsolationForest loaded ({len(expected_features)} trained features, "
                    f"{len(overlap)} matched in input); using IQR + physical-range checks on mapped columns."
                )
        except Exception as exc:
            notes.append(f"Could not apply IsolationForest ({exc}); using IQR + physical-range checks.")
    else:
        notes.append("IsolationForest model files not found; using IQR + physical-range checks.")

    # Statistical IQR + physical-range check on mapped numeric columns
    stat_anomaly_indices: set[int] = set()
    feature_anomalies: dict[str, int] = {}

    for col in met_cols:
        series = pd.to_numeric(mapped_df[col], errors="coerce").dropna()
        if series.empty:
            continue
        col_flags: set[int] = set()

        if col in PHYSICAL_RANGES:
            lo, hi = PHYSICAL_RANGES[col]
            out_idx = series[(series < lo) | (series > hi)].index
            col_flags.update(int(i) for i in out_idx)

        if len(series) >= 8:
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                lower = q1 - 3.0 * iqr
                upper = q3 + 3.0 * iqr
                iqr_idx = series[(series < lower) | (series > upper)].index
                col_flags.update(int(i) for i in iqr_idx)

        if col_flags:
            feature_anomalies[col] = len(col_flags)
            stat_anomaly_indices.update(col_flags)

    combined_indices = sorted(if_anomaly_indices | stat_anomaly_indices)
    return AnomalyReport(
        total_rows=total_rows,
        missing_value_count=missing_count,
        duplicate_timestamp_count=dup_ts_count,
        anomaly_count=len(combined_indices),
        model_used=model_used,
        model_loaded=model_loaded,
        anomaly_row_indices=combined_indices,
        feature_anomalies=feature_anomalies,
        notes=notes,
    )
