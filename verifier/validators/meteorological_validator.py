"""Meteorological value range and type validation against schema rules."""

from __future__ import annotations

from typing import Any

from utils.file_parser import ParsedOutputFile, safe_float


def validate_meteorological_values(parsed: ParsedOutputFile, schema: dict[str, Any]) -> list[str]:
    """Validate numeric types, allowed values, and physical bounds (ignoring missing codes)."""
    errors: list[str] = []
    columns = schema.get("columns", [])

    for row_idx, row in enumerate(parsed.records, start=1):
        for col_spec in columns:
            c_idx = col_spec["index"]
            if c_idx >= len(row):
                continue
            token = row[c_idx]
            val = safe_float(token)
            if val is None:
                errors.append(
                    f"{parsed.file_path.name} record {row_idx} ({col_spec['name']}): "
                    f"non-numeric value '{token}'."
                )
                continue

            missing_codes: list[float] = []
            if col_spec.get("missing") is not None:
                missing_codes.append(float(col_spec["missing"]))
            for mv in col_spec.get("missing_values", []):
                missing_codes.append(float(mv))
            if any(abs(val - mc) < 1e-6 for mc in missing_codes):
                continue

            allowed = col_spec.get("allowed")
            if allowed is not None and int(round(val)) not in allowed:
                errors.append(
                    f"{parsed.file_path.name} record {row_idx} ({col_spec['name']}): "
                    f"value {val} not in allowed {allowed}."
                )

            c_min = col_spec.get("min")
            c_max = col_spec.get("max")
            if c_min is not None and val < float(c_min):
                errors.append(
                    f"{parsed.file_path.name} record {row_idx} ({col_spec['name']}): "
                    f"{val} < min {c_min}."
                )
            if c_max is not None and val > float(c_max):
                errors.append(
                    f"{parsed.file_path.name} record {row_idx} ({col_spec['name']}): "
                    f"{val} > max {c_max}."
                )

    return errors
