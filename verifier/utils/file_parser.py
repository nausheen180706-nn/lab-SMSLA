"""Parsers for AERMET .sfc and .pfl/.plc output files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from utils.file_reader import read_text_lines


@dataclass
class ParsedOutputFile:
    """Structured representation of a parsed SFC or PFL file."""

    file_path: Path
    header: str | None
    records: list[list[str]]


def parse_sfc_file(file_path: Path) -> ParsedOutputFile:
    """Parse an AERMET .sfc file (1 header line + hourly space-separated rows)."""
    lines = read_text_lines(file_path)
    if not lines:
        return ParsedOutputFile(file_path=file_path, header=None, records=[])
    header = lines[0]
    records = [ln.split() for ln in lines[1:]]
    return ParsedOutputFile(file_path=file_path, header=header, records=records)


def parse_pfl_file(file_path: Path) -> ParsedOutputFile:
    """Parse an AERMET .pfl/.plc profile file (space-separated rows, no header)."""
    lines = read_text_lines(file_path)
    records = [ln.split() for ln in lines]
    return ParsedOutputFile(file_path=file_path, header=None, records=records)


def safe_float(token: str) -> float | None:
    try:
        return float(token)
    except (TypeError, ValueError):
        return None
