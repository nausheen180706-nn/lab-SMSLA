"""Validator and parser for AERMOD concentration plot/post (.plt / .pst) and output (.out) files."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

_AERMOD_SUCCESS_RE = re.compile(r"\*\*\*\s*AERMOD\s+Finishes\s+Successfully\s*\*\*\*", re.IGNORECASE)
_FATAL_RE = re.compile(r"A\s+Total\s+of\s+(\d+)\s+Fatal\s+Error\s+Message", re.IGNORECASE)


def parse_aermod_concentration_records(file_path: Path) -> list[dict[str, Any]]:
    """Parse receptor concentration records from an AERMOD .PLT or .PST file."""
    records: list[dict[str, Any]] = []
    if not file_path.exists():
        return records

    for raw in file_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            x = float(parts[0])
            y = float(parts[1])
            conc = float(parts[2])
            zelev = float(parts[3]) if len(parts) > 3 else 0.0
            zhill = float(parts[4]) if len(parts) > 4 else 0.0
            records.append({
                "x": x,
                "y": y,
                "avgconc": conc,
                "zelev": zelev,
                "zhill": zhill,
                "ave": parts[6] if len(parts) > 6 else "",
                "grp": parts[7] if len(parts) > 7 else "",
                "date": parts[8] if len(parts) > 8 else "",
            })
        except ValueError:
            continue
    return records


def validate_aermod_file(file_path: Path) -> dict[str, Any]:
    """Validate an AERMOD concentration (.plt/.pst) or summary (.out) file."""
    errors: list[str] = []
    warnings: list[str] = []

    if not file_path.exists():
        return {
            "is_valid": False,
            "errors": [f"AERMOD file not found: {file_path}"],
            "warnings": [],
            "record_count": 0,
        }

    text = file_path.read_text(encoding="utf-8", errors="ignore")
    if not text.strip():
        return {
            "is_valid": False,
            "errors": [f"AERMOD file is empty: {file_path}"],
            "warnings": [],
            "record_count": 0,
        }

    if file_path.suffix.lower() == ".out":
        if not _AERMOD_SUCCESS_RE.search(text):
            errors.append("AERMOD .out file did not report successful completion.")
        fatal_m = _FATAL_RE.search(text)
        if fatal_m and int(fatal_m.group(1)) > 0:
            errors.append(f"AERMOD .out reported {fatal_m.group(1)} fatal error(s).")
        return {
            "is_valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "record_count": 1 if len(errors) == 0 else 0,
        }

    records = parse_aermod_concentration_records(file_path)
    if not records:
        errors.append("No valid AERMOD concentration records found in plot/post file.")

    neg_conc = sum(1 for r in records if r["avgconc"] < 0.0)
    if neg_conc > 0:
        errors.append(f"Found {neg_conc} negative concentration value(s).")

    return {
        "is_valid": len(errors) == 0 and len(records) > 0,
        "errors": errors,
        "warnings": warnings,
        "record_count": len(records),
    }
