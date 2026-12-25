"""Numeric comparison module for SFC and PFL columns."""

from __future__ import annotations

from typing import Any

from utils.file_parser import ParsedOutputFile, safe_float
from utils.metrics import compute_numeric_metrics


def compare_numeric_columns(
    expected: ParsedOutputFile,
    actual: ParsedOutputFile,
    schema: dict[str, Any],
    rules: dict[str, Any],
) -> dict[str, Any]:
    """Compare numeric columns row-by-row within configured tolerances."""
    default_tol = float(rules.get("default_tolerance", 0.01))
    field_tols = rules.get("field_tolerances", {})
    n_rows = min(len(expected.records), len(actual.records))

    field_results: dict[str, Any] = {}
    all_passed = True

    for col_spec in schema.get("columns", []):
        idx = col_spec["index"]
        name = col_spec["name"]
        tol = float(field_tols.get(name, default_tol))
        missing_codes: list[float] = []
        if col_spec.get("missing") is not None:
            missing_codes.append(float(col_spec["missing"]))
        for mv in col_spec.get("missing_values", []):
            missing_codes.append(float(mv))

        diffs: list[float] = []
        mismatches: list[dict[str, Any]] = []
        for r in range(n_rows):
            if idx >= len(expected.records[r]) or idx >= len(actual.records[r]):
                continue
            exp_val = safe_float(expected.records[r][idx])
            act_val = safe_float(actual.records[r][idx])
            if exp_val is None or act_val is None:
                continue
            exp_is_missing = any(abs(exp_val - mc) < 1e-6 for mc in missing_codes)
            act_is_missing = any(abs(act_val - mc) < 1e-6 for mc in missing_codes)
            if exp_is_missing and act_is_missing:
                diffs.append(0.0)
                continue
            diff = abs(exp_val - act_val)
            diffs.append(diff)
            if diff > tol:
                mismatches.append({
                    "row": r + 1,
                    "expected": exp_val,
                    "actual": act_val,
                    "abs_diff": round(diff, 6),
                    "tolerance": tol,
                })

        metrics = compute_numeric_metrics(diffs)
        compared_count = len(diffs)
        match_count = compared_count - len(mismatches)
        missing_count = max(0, n_rows - compared_count)
        accuracy_pct = round((match_count / compared_count) * 100.0, 2) if compared_count > 0 else 0.0
        matching_record_pct = round((match_count / n_rows) * 100.0, 2) if n_rows > 0 else 0.0
        missing_record_pct = round((missing_count / n_rows) * 100.0, 2) if n_rows > 0 else 0.0
        passed = len(mismatches) == 0
        if not passed:
            all_passed = False
        field_results[name] = {
            "tolerance": tol,
            "passed": passed,
            "mismatch_count": len(mismatches),
            "accuracy_pct": accuracy_pct,
            "matching_record_pct": matching_record_pct,
            "missing_record_pct": missing_record_pct,
            "metrics": metrics,
            "sample_mismatches": mismatches[:10],
        }

    return {"passed": all_passed, "rows_compared": n_rows, "fields": field_results}
