"""Numeric error and summary metrics for verifier comparisons."""

from __future__ import annotations

import math
from typing import Sequence


def compute_numeric_metrics(diffs: Sequence[float]) -> dict[str, float]:
    """Compute MAE, RMSE, and Max Absolute Error from a list of absolute differences."""
    if not diffs:
        return {"count": 0, "mae": 0.0, "rmse": 0.0, "max_abs_error": 0.0}
    abs_diffs = [abs(d) for d in diffs]
    n = len(abs_diffs)
    mae = sum(abs_diffs) / n
    rmse = math.sqrt(sum(d * d for d in abs_diffs) / n)
    return {
        "count": n,
        "mae": round(mae, 6),
        "rmse": round(rmse, 6),
        "max_abs_error": round(max(abs_diffs), 6),
    }
