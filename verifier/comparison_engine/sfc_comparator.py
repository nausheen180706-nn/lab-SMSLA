"""SFC comparator orchestrating structural, numeric, and schema validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from comparison_engine.numeric_comparator import compare_numeric_columns
from comparison_engine.structural_comparator import compare_structure
from utils.file_parser import ParsedOutputFile, parse_sfc_file, safe_float
from validators.sfc_validator import validate_sfc_file


def _sfc_ts_key(row: list[str]) -> tuple[int, int, int, int] | None:
    if len(row) < 5:
        return None
    try:
        yr = int(float(row[0]))
        if yr < 100:
            yr += 2000
        return (yr, int(float(row[1])), int(float(row[2])), int(float(row[4])))
    except ValueError:
        return None


def _is_padded_unmeasured_sfc_row(row: list[str]) -> bool:
    """Return True if an AERMET SFC row has missing WS (999.0) and Temp (999.0)."""
    if len(row) < 19:
        return False
    ws = safe_float(row[15])
    temp = safe_float(row[18])
    return (ws is not None and abs(ws - 999.0) < 1e-3) and (temp is not None and abs(temp - 999.0) < 1e-3)


def compare_sfc(
    expected_path: Path,
    actual_path: Path,
    schema: dict[str, Any],
    rules: dict[str, Any],
) -> dict[str, Any]:
    """Run full validation and timestamp-aligned comparison on expected vs. actual .sfc files."""
    expected_parsed = parse_sfc_file(expected_path)
    actual_parsed = parse_sfc_file(actual_path)

    exp_val = validate_sfc_file(expected_path, schema)
    act_val = validate_sfc_file(actual_path, schema)

    exp_by_ts: dict[tuple[int, int, int, int], list[str]] = {}
    for r in expected_parsed.records:
        k = _sfc_ts_key(r)
        if k is not None and k not in exp_by_ts:
            exp_by_ts[k] = r

    act_by_ts: dict[tuple[int, int, int, int], list[str]] = {}
    for r in actual_parsed.records:
        k = _sfc_ts_key(r)
        if k is not None and k not in act_by_ts:
            act_by_ts[k] = r

    matched_keys = [k for k in act_by_ts if k in exp_by_ts]
    expected_only_keys = [k for k in exp_by_ts if k not in act_by_ts]
    actual_only_keys = [k for k in act_by_ts if k not in exp_by_ts]
    padded_only_count = sum(1 for k in expected_only_keys if _is_padded_unmeasured_sfc_row(exp_by_ts[k]))

    if matched_keys:
        exp_aligned = ParsedOutputFile(
            file_path=expected_parsed.file_path,
            header=expected_parsed.header,
            records=[exp_by_ts[k] for k in matched_keys],
        )
        act_aligned = ParsedOutputFile(
            file_path=actual_parsed.file_path,
            header=actual_parsed.header,
            records=[act_by_ts[k] for k in matched_keys],
        )
    else:
        exp_aligned = expected_parsed
        act_aligned = actual_parsed

    structural = compare_structure(exp_aligned, act_aligned)
    structural["expected_rows"] = len(expected_parsed.records)
    structural["actual_rows"] = len(actual_parsed.records)
    structural["matched_rows"] = len(matched_keys)
    structural["padded_expected_only_rows"] = padded_only_count
    structural["unmatched_expected_rows"] = len(expected_only_keys) - padded_only_count
    structural["unmatched_actual_rows"] = len(actual_only_keys)
    # Allow partial-day observed rows when every extra expected row is an unmeasured AERMET padded hour
    structural["row_count_match"] = (
        len(matched_keys) > 0
        and len(actual_only_keys) == 0
        and len(expected_only_keys) == padded_only_count
    )
    structural["passed"] = structural["row_count_match"] and len(structural["column_count_mismatches"]) == 0

    numeric = compare_numeric_columns(exp_aligned, act_aligned, schema, rules)

    overall_passed = exp_val["is_valid"] and act_val["is_valid"] and structural["passed"] and numeric["passed"]
    return {
        "file_type": "SFC",
        "expected_file": str(expected_path),
        "actual_file": str(actual_path),
        "passed": overall_passed,
        "expected_validation": exp_val,
        "actual_validation": act_val,
        "structural": structural,
        "numeric": numeric,
    }
