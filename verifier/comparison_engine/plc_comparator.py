"""PLC comparator orchestrating structural, numeric, and schema validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from comparison_engine.numeric_comparator import compare_numeric_columns
from comparison_engine.structural_comparator import compare_structure
from utils.file_parser import parse_pfl_file
from validators.pfl_validator import validate_pfl_file


def compare_plc(
    expected_path: Path,
    actual_path: Path,
    schema: dict[str, Any],
    rules: dict[str, Any],
) -> dict[str, Any]:
    """Run full validation and comparison on expected vs. actual .plc files."""
    expected_parsed = parse_pfl_file(expected_path)
    actual_parsed = parse_pfl_file(actual_path)

    exp_val = validate_pfl_file(expected_path, schema)
    act_val = validate_pfl_file(actual_path, schema)
    structural = compare_structure(expected_parsed, actual_parsed)
    numeric = compare_numeric_columns(expected_parsed, actual_parsed, schema, rules)

    overall_passed = exp_val["is_valid"] and act_val["is_valid"] and structural["passed"] and numeric["passed"]
    return {
        "file_type": "PLC",
        "expected_file": str(expected_path),
        "actual_file": str(actual_path),
        "passed": overall_passed,
        "expected_validation": exp_val,
        "actual_validation": act_val,
        "structural": structural,
        "numeric": numeric,
    }


def validate_plc_standalone(
    actual_path: Path,
    schema: dict[str, Any],
) -> dict[str, Any]:
    """Validate project-specific PLC output independently against plc_schema.json."""
    actual_parsed = parse_pfl_file(actual_path)
    act_val = validate_pfl_file(actual_path, schema)
    return {
        "file_type": "PLC",
        "expected_file": "plc_schema.json (LAB_SMSLA_CUSTOM_PLC)",
        "actual_file": str(actual_path),
        "passed": act_val["is_valid"],
        "expected_validation": {"is_valid": True, "errors": []},
        "actual_validation": act_val,
        "structural": {
            "passed": act_val["is_valid"],
            "expected_rows": len(actual_parsed.records),
            "actual_rows": len(actual_parsed.records),
        },
        "numeric": {"passed": act_val["is_valid"], "rows_compared": len(actual_parsed.records), "fields": {}},
    }
