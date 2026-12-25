"""AERMAP terrain/receptor output comparator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from utils.metrics import compute_numeric_metrics
from validators.aermap_validator import parse_aermap_receptor_records, validate_aermap_file


def compare_aermap(
    expected_path: Path,
    actual_path: Path,
    tolerance_m: float = 0.1,
) -> dict[str, Any]:
    """Compare expected vs. actual AERMAP receptor elevation and hill height scale outputs."""
    exp_val = validate_aermap_file(expected_path)
    act_val = validate_aermap_file(actual_path)

    exp_recs = parse_aermap_receptor_records(expected_path)
    act_recs = parse_aermap_receptor_records(actual_path)

    n = min(len(exp_recs), len(act_recs))
    zelev_diffs: list[float] = []
    zhill_diffs: list[float] = []
    mismatches = 0

    for i in range(n):
        dz = abs(exp_recs[i]["zelev"] - act_recs[i]["zelev"])
        dh = abs(exp_recs[i]["zhill"] - act_recs[i]["zhill"])
        zelev_diffs.append(dz)
        zhill_diffs.append(dh)
        if dz > tolerance_m or dh > tolerance_m:
            mismatches += 1

    row_match = len(exp_recs) == len(act_recs)
    numeric_passed = mismatches == 0 and n > 0
    overall_passed = exp_val["is_valid"] and act_val["is_valid"] and row_match and numeric_passed

    return {
        "file_type": "AERMAP",
        "expected_file": str(expected_path),
        "actual_file": str(actual_path),
        "passed": overall_passed,
        "expected_validation": exp_val,
        "actual_validation": act_val,
        "structural": {
            "passed": row_match,
            "expected_rows": len(exp_recs),
            "actual_rows": len(act_recs),
        },
        "numeric": {
            "passed": numeric_passed,
            "rows_compared": n,
            "fields": {
                "zelev": {
                    "tolerance": tolerance_m,
                    "passed": all(d <= tolerance_m for d in zelev_diffs) if zelev_diffs else False,
                    "metrics": compute_numeric_metrics(zelev_diffs),
                },
                "zhill": {
                    "tolerance": tolerance_m,
                    "passed": all(d <= tolerance_m for d in zhill_diffs) if zhill_diffs else False,
                    "metrics": compute_numeric_metrics(zhill_diffs),
                },
            },
        },
    }
