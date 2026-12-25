"""AERMOD dispersion concentration output comparator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from utils.metrics import compute_numeric_metrics
from validators.aermod_validator import parse_aermod_concentration_records, validate_aermod_file


def compare_aermod(
    expected_path: Path,
    actual_path: Path,
    tolerance_conc: float = 1e-3,
) -> dict[str, Any]:
    """Compare expected vs. actual AERMOD concentration (.plt/.pst) outputs."""
    exp_val = validate_aermod_file(expected_path)
    act_val = validate_aermod_file(actual_path)

    exp_recs = parse_aermod_concentration_records(expected_path)
    act_recs = parse_aermod_concentration_records(actual_path)

    n = min(len(exp_recs), len(act_recs))
    conc_diffs: list[float] = []
    mismatches = 0

    for i in range(n):
        dc = abs(exp_recs[i]["avgconc"] - act_recs[i]["avgconc"])
        conc_diffs.append(dc)
        if dc > tolerance_conc:
            mismatches += 1

    row_match = len(exp_recs) == len(act_recs)
    numeric_passed = mismatches == 0 and n > 0
    overall_passed = exp_val["is_valid"] and act_val["is_valid"] and row_match and numeric_passed

    return {
        "file_type": "AERMOD",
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
                "avgconc": {
                    "tolerance": tolerance_conc,
                    "passed": all(d <= tolerance_conc for d in conc_diffs) if conc_diffs else False,
                    "metrics": compute_numeric_metrics(conc_diffs),
                },
            },
        },
    }
