"""Structural/format validation against SFC and PFL JSON schemas."""

from __future__ import annotations

from typing import Any

from utils.file_parser import ParsedOutputFile


def validate_file_format(parsed: ParsedOutputFile, schema: dict[str, Any]) -> list[str]:
    """Validate header presence, record existence, and column count per record."""
    errors: list[str] = []
    header_lines = int(schema.get("header_lines", 0))
    if header_lines > 0 and not parsed.header:
        errors.append(f"{parsed.file_path.name}: Missing required header line.")
    if not parsed.records:
        errors.append(f"{parsed.file_path.name}: File contains zero data records.")
        return errors

    min_cols = schema.get("min_columns")
    exact_cols = schema.get("expected_columns")
    for idx, row in enumerate(parsed.records, start=1):
        if exact_cols is not None and len(row) != exact_cols:
            errors.append(
                f"{parsed.file_path.name} record {idx}: expected {exact_cols} columns, got {len(row)}."
            )
        elif min_cols is not None and len(row) < min_cols:
            errors.append(
                f"{parsed.file_path.name} record {idx}: expected >= {min_cols} columns, got {len(row)}."
            )
    return errors
