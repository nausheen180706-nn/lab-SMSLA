"""Timestamp validation for SFC and PFL records."""

from __future__ import annotations

from utils.file_parser import ParsedOutputFile


def validate_timestamps(parsed: ParsedOutputFile, is_sfc: bool = True) -> list[str]:
    """Validate year, month, day, Julian day (for SFC), and hour (1-24)."""
    errors: list[str] = []
    for idx, row in enumerate(parsed.records, start=1):
        if len(row) < (5 if is_sfc else 4):
            continue
        try:
            yr = int(row[0])
            mo = int(row[1])
            dy = int(row[2])
            if is_sfc:
                jdy = int(row[3])
                hr = int(row[4])
                if not (1 <= jdy <= 366):
                    errors.append(f"{parsed.file_path.name} record {idx}: invalid Julian day {jdy}.")
            else:
                hr = int(row[3])
            if yr < 0 or not (1 <= mo <= 12) or not (1 <= dy <= 31) or not (1 <= hr <= 24):
                errors.append(
                    f"{parsed.file_path.name} record {idx}: invalid date/hour ({yr}, {mo}, {dy}, {hr})."
                )
        except ValueError:
            errors.append(f"{parsed.file_path.name} record {idx}: non-integer timestamp field.")
    return errors
