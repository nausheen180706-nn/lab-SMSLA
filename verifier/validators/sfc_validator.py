"""SFC file validator combining format, timestamp, and meteorological checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from utils.file_parser import parse_sfc_file
from validators.format_validator import validate_file_format
from validators.meteorological_validator import validate_meteorological_values
from validators.timestamp_validator import validate_timestamps


def validate_sfc_file(file_path: Path, schema: dict[str, Any]) -> dict[str, Any]:
    """Validate an SFC file and return structured validation results."""
    parsed = parse_sfc_file(file_path)
    errors = []
    errors.extend(validate_file_format(parsed, schema))
    errors.extend(validate_timestamps(parsed, is_sfc=True))
    errors.extend(validate_meteorological_values(parsed, schema))
    return {
        "file": str(file_path),
        "record_count": len(parsed.records),
        "is_valid": len(errors) == 0,
        "errors": errors,
    }
