"""Modular tabular parser for laboratory and meteorological reports (.xlsx, .xls, .csv)."""

from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

SUPPORTED_INPUT_EXTENSIONS = {".xlsx", ".xls", ".csv"}
SUPPORTED_EXCEL_EXTENSIONS = SUPPORTED_INPUT_EXTENSIONS  # Backward-compatible alias

_UNIT_IN_PARENS_RE = re.compile(r"[\(\[]\s*([^\)\]]+?)\s*[\)\]]\s*$")
_UNIT_AFTER_DASH_RE = re.compile(r"\s+-\s+(.+?)\s*$")
_KNOWN_UNIT_TOKENS = {
    "c", "°c", "degc", "celsius", "k", "kelvin", "f", "°f", "fahrenheit",
    "m/s", "mps", "km/h", "kmh", "kph", "mph", "knots", "kt",
    "deg", "degree", "degrees", "°",
    "%", "pct", "percent",
    "hpa", "mb", "mbar", "pa", "kpa", "atm", "mm hg", "mmhg",
    "mm", "cm", "in", "inch", "mm/hr", "mm/h",
    "w/m2", "w/m^2", "ly", "m", "meters", "ft", "km",
}


@dataclass
class ParsedWorksheet:
    """Represents a single parsed worksheet or CSV table with extracted headers, units, and data."""

    sheet_name: str
    dataframe: pd.DataFrame
    detected_units: dict[str, str] = field(default_factory=dict)
    header_row_index: int = 0


@dataclass
class ParsedWorkbook:
    """Represents all relevant worksheets parsed from an Excel or CSV file."""

    file_path: Path
    worksheets: list[ParsedWorksheet] = field(default_factory=list)
    skipped_sheets: list[tuple[str, str]] = field(default_factory=list)


def _extract_unit_from_header(header: str) -> tuple[str, str | None]:
    """Split 'Temperature (°C)' or 'Temp - °C' into ('Temperature'/'Temp', '°C')."""
    text = str(header).strip()

    match_parens = _UNIT_IN_PARENS_RE.search(text)
    if match_parens:
        unit_candidate = match_parens.group(1).strip()
        if unit_candidate.lower() in _KNOWN_UNIT_TOKENS or len(unit_candidate) <= 8:
            clean_name = text[: match_parens.start()].strip()
            return clean_name or text, unit_candidate

    match_dash = _UNIT_AFTER_DASH_RE.search(text)
    if match_dash:
        unit_candidate = match_dash.group(1).strip()
        if unit_candidate.lower() in _KNOWN_UNIT_TOKENS:
            clean_name = text[: match_dash.start()].strip()
            return clean_name or text, unit_candidate

    return text, None


def _detect_header_row(raw_df: pd.DataFrame, max_scan_rows: int = 20) -> int:
    """Find the most likely header row in a sheet that may have title/banner rows."""
    best_row = 0
    best_score = -1
    scan_limit = min(len(raw_df), max_scan_rows)

    for idx in range(scan_limit):
        row_vals = raw_df.iloc[idx].tolist()
        non_empty = [str(v).strip() for v in row_vals if pd.notna(v) and str(v).strip() != ""]
        if len(non_empty) < 2:
            continue
        unique_strs = {
            v for v in non_empty
            if not v.replace(".", "", 1).replace("-", "", 1).isdigit()
        }
        # Reward rows with many unique text headers (avoids repeated station-title banner rows)
        score = len(unique_strs) * 3 + len(set(non_empty))
        if score > best_score:
            best_score = score
            best_row = idx

    return best_row


def _is_units_row(row_values: list[Any]) -> bool:
    """Determine if the row immediately below headers contains unit labels."""
    non_empty = [str(v).strip() for v in row_values if pd.notna(v) and str(v).strip() != ""]
    if not non_empty:
        return False
    unit_matches = sum(1 for val in non_empty if val.lower() in _KNOWN_UNIT_TOKENS)
    return unit_matches >= max(1, len(non_empty) // 2)


def _make_unique_columns(columns: list[str]) -> list[str]:
    """Ensure column names are non-empty and unique."""
    seen: dict[str, int] = {}
    result: list[str] = []
    for idx, col in enumerate(columns):
        base = col.strip() if col and str(col).strip() else f"Column_{idx + 1}"
        if base in seen:
            seen[base] += 1
            result.append(f"{base}_{seen[base]}")
        else:
            seen[base] = 0
            result.append(base)
    return result


def _extract_worksheet_from_raw(raw_df: pd.DataFrame, sheet_name: str) -> ParsedWorksheet | None:
    """Extract headers, units, and data rows from a headerless raw DataFrame."""
    if raw_df.dropna(how="all").empty or len(raw_df) < 2:
        return None

    header_idx = _detect_header_row(raw_df)
    raw_headers = raw_df.iloc[header_idx].tolist()

    clean_headers: list[str] = []
    detected_units: dict[str, str] = {}
    for col_pos, raw_h in enumerate(raw_headers):
        h_str = f"Column_{col_pos + 1}" if pd.isna(raw_h) else str(raw_h).strip()
        clean_name, unit = _extract_unit_from_header(h_str)
        clean_headers.append(clean_name)
        if unit:
            detected_units[clean_name] = unit

    clean_headers = _make_unique_columns(clean_headers)
    data_start_idx = header_idx + 1

    if data_start_idx < len(raw_df):
        next_row = raw_df.iloc[data_start_idx].tolist()
        if _is_units_row(next_row):
            for col_name, unit_cell in zip(clean_headers, next_row):
                if pd.notna(unit_cell) and str(unit_cell).strip():
                    detected_units.setdefault(col_name, str(unit_cell).strip())
            data_start_idx += 1

    data_df = raw_df.iloc[data_start_idx:].copy()
    data_df.columns = clean_headers
    data_df = data_df.dropna(how="all").reset_index(drop=True)

    if data_df.empty:
        return None

    logger.info(
        "Parsed '%s': %d rows, %d columns (header row %d)",
        sheet_name,
        len(data_df),
        len(data_df.columns),
        header_idx + 1,
    )
    return ParsedWorksheet(
        sheet_name=sheet_name,
        dataframe=data_df,
        detected_units=detected_units,
        header_row_index=header_idx,
    )


def _detect_csv_encoding_and_delimiter(file_path: Path) -> tuple[str, str]:
    """Detect CSV text encoding (including UTF-8 BOM and cp1252) and delimiter."""
    raw_bytes = file_path.read_bytes()
    if not raw_bytes.strip():
        raise ValueError(f"CSV file is empty: {file_path.name}")

    chosen_encoding = "utf-8-sig"
    decoded_sample = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded_sample = raw_bytes[:16384].decode(enc)
            chosen_encoding = enc
            break
        except UnicodeDecodeError:
            continue

    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(decoded_sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    return chosen_encoding, delimiter


def _parse_csv_file(file_path: Path) -> ParsedWorkbook:
    """Parse a CSV file into a ParsedWorkbook using pandas.read_csv()."""
    encoding, delimiter = _detect_csv_encoding_and_delimiter(file_path)
    logger.info("Reading CSV file: %s (encoding=%s, delimiter=%r)", file_path.name, encoding, delimiter)

    try:
        raw_df = pd.read_csv(
            file_path,
            sep=delimiter,
            encoding=encoding,
            header=None,
            engine="python",
        )
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"CSV file is empty or has no readable columns: {file_path.name}") from exc
    except Exception as exc:
        raise ValueError(f"Invalid or unreadable CSV file '{file_path.name}': {exc}") from exc

    workbook = ParsedWorkbook(file_path=file_path)
    ws = _extract_worksheet_from_raw(raw_df, sheet_name=file_path.stem)
    if ws is None:
        workbook.skipped_sheets.append((file_path.stem, "empty or no data rows below header"))
    else:
        workbook.worksheets.append(ws)
    return workbook


def parse_excel_workbook(file_path: Path) -> ParsedWorkbook:
    """
    Parse an .xlsx, .xls, or .csv file into a ParsedWorkbook.
    Preserves the original file and extracts headers, units, and tabular rows.
    """
    if not file_path.exists() or not file_path.is_file():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_INPUT_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format '{file_path.suffix}'. "
            "Accepted formats: .xlsx, .xls, .csv."
        )

    if suffix == ".csv":
        return _parse_csv_file(file_path)

    engine = "openpyxl" if suffix == ".xlsx" else "xlrd"
    logger.info("Reading Excel workbook: %s (engine=%s)", file_path.name, engine)

    try:
        excel_file = pd.ExcelFile(file_path, engine=engine)
    except Exception as exc:
        raise ValueError(f"Invalid or unreadable Excel file '{file_path.name}': {exc}") from exc

    workbook = ParsedWorkbook(file_path=file_path)
    with excel_file:
        for sheet_name in excel_file.sheet_names:
            raw_df = pd.read_excel(excel_file, sheet_name=sheet_name, header=None)
            ws = _extract_worksheet_from_raw(raw_df, sheet_name=sheet_name)
            if ws is None:
                reason = "empty or no data rows below header"
                workbook.skipped_sheets.append((sheet_name, reason))
                logger.info("Skipping worksheet '%s': %s", sheet_name, reason)
            else:
                workbook.worksheets.append(ws)

    return workbook
