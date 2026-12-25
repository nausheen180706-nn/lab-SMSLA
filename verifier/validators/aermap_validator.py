"""Validator for AERMAP receptor (.rou / .out) and source (.sou) terrain outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def parse_aermap_receptor_records(file_path: Path) -> list[dict[str, Any]]:
    """Parse DISCCART / GRIDCART ELEV / HILL records from an AERMAP receptor output file."""
    records: list[dict[str, Any]] = []
    if not file_path.exists():
        return records

    for raw in file_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("**"):
            continue
        parts = line.split()
        upper = line.upper()
        if upper.startswith("RE DISCCART") and len(parts) >= 6:
            try:
                records.append({
                    "kind": "DISCCART",
                    "x": float(parts[2]),
                    "y": float(parts[3]),
                    "zelev": float(parts[4]),
                    "zhill": float(parts[5]),
                })
            except ValueError:
                continue
        elif upper.startswith("DISCCART") and len(parts) >= 5:
            try:
                records.append({
                    "kind": "DISCCART",
                    "x": float(parts[1]),
                    "y": float(parts[2]),
                    "zelev": float(parts[3]),
                    "zhill": float(parts[4]),
                })
            except ValueError:
                continue
    return records


def validate_aermap_file(file_path: Path) -> dict[str, Any]:
    """Validate an AERMAP receptor output file for structure, elevations, and hill height scales."""
    errors: list[str] = []
    warnings: list[str] = []

    if not file_path.exists():
        return {
            "is_valid": False,
            "errors": [f"AERMAP output file not found: {file_path}"],
            "warnings": [],
            "record_count": 0,
        }

    text = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return {
            "is_valid": False,
            "errors": ["AERMAP output file is empty."],
            "warnings": [],
            "record_count": 0,
        }

    non_comments = [ln for ln in lines if not ln.lstrip().startswith("**")]
    if not non_comments:
        errors.append("AERMAP output file contains only header comments and no receptor/source data.")

    records = parse_aermap_receptor_records(file_path)
    missing_elev = sum(1 for r in records if r["zelev"] <= -9999.0)
    if missing_elev > 0:
        warnings.append(f"Found {missing_elev} receptor(s) with missing elevation (-9999.0).")

    hill_lt_elev = sum(1 for r in records if r["zhill"] > -9000 and r["zelev"] > -9000 and r["zhill"] < r["zelev"])
    if hill_lt_elev > 0:
        errors.append(f"Found {hill_lt_elev} receptor(s) where hill height scale < base elevation.")

    return {
        "is_valid": len(errors) == 0 and len(non_comments) > 0,
        "errors": errors,
        "warnings": warnings,
        "record_count": len(records) if records else len(non_comments),
    }
