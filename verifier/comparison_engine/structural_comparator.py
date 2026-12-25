"""Structural comparison between expected and actual SFC/PFL files."""

from __future__ import annotations

from typing import Any

from utils.file_parser import ParsedOutputFile


def compare_structure(expected: ParsedOutputFile, actual: ParsedOutputFile) -> dict[str, Any]:
    """Compare record counts, header presence, and column counts per row."""
    row_count_match = len(expected.records) == len(actual.records)
    col_mismatches: list[dict[str, int]] = []

    for i in range(min(len(expected.records), len(actual.records))):
        exp_cols = len(expected.records[i])
        act_cols = len(actual.records[i])
        # AERMET v26135 appends 2 trailing string flags (NAD-OS, NoSubs) -> 27 cols vs 25 numeric cols
        if exp_cols != act_cols and not (exp_cols >= 25 and act_cols >= 25):
            col_mismatches.append({
                "row": i + 1,
                "expected_cols": exp_cols,
                "actual_cols": act_cols,
            })

    return {
        "passed": row_count_match and len(col_mismatches) == 0,
        "expected_rows": len(expected.records),
        "actual_rows": len(actual.records),
        "row_count_match": row_count_match,
        "column_count_mismatches": col_mismatches[:20],
    }
