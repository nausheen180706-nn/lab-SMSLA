"""Validation module for laboratory Excel and CSV data before AERMOD SFC/PLC generation."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

SUPPORTED_UNITS: dict[str, set[str]] = {
    "temperature": {"c", "°c", "degc", "celsius", "k", "kelvin", "f", "°f", "fahrenheit"},
    "wind_speed": {"m/s", "mps", "km/h", "kmh", "kph", "mph", "knots", "kt"},
    "wind_direction": {"deg", "degree", "degrees", "°"},
    "humidity": {"%", "pct", "percent"},
    "pressure": {"hpa", "mb", "mbar", "pa", "kpa", "atm", "mm hg", "mmhg"},
    "rainfall": {"mm", "cm", "in", "inch", "mm/hr", "mm/h"},
    "height": {"m", "meters", "ft"},
}

PHYSICAL_RANGES: dict[str, tuple[float, float]] = {
    "wind_speed": (0.0, 120.0),
    "wind_direction": (0.0, 360.0),
    "humidity": (0.0, 100.0),
    "rainfall": (0.0, 1000.0),
    "cloud_cover": (0.0, 10.0),
}

COMPASS_TO_DEGREES: dict[str, float] = {
    "N": 0.0, "NNE": 22.5, "NE": 45.0, "ENE": 67.5,
    "E": 90.0, "ESE": 112.5, "SE": 135.0, "SSE": 157.5,
    "S": 180.0, "SSW": 202.5, "SW": 225.0, "WSW": 247.5,
    "W": 270.0, "WNW": 292.5, "NW": 315.0, "NNW": 337.5,
}

_DOT_TIME_RE = re.compile(r"(\s+)(\d{1,2})\.(\d{2})$")


def parse_timestamps(df: pd.DataFrame) -> pd.Series:
    """Parse timestamp (or date + time) columns, including dot-separated times like '12-03-2026 0.05'."""
    if "timestamp" in df.columns:
        raw_ts = df["timestamp"].astype(str).str.strip()
    else:
        raw_ts = df["date"].astype(str).str.strip() + " " + df["time"].astype(str).str.strip()

    normalized_ts = raw_ts.str.replace(_DOT_TIME_RE, r"\1\2:\3", regex=True)
    parsed = pd.to_datetime(normalized_ts, errors="coerce", dayfirst=False)
    if parsed.isna().all():
        parsed = pd.to_datetime(normalized_ts, errors="coerce", dayfirst=True)
    return parsed


def normalize_wind_direction_series(series: pd.Series) -> pd.Series:
    """Convert numeric or compass-cardinal wind directions (e.g. 'NNE') to degrees."""
    def _conv(val: object) -> object:
        if pd.isna(val):
            return None
        text = str(val).strip()
        if text in {"", "--", "---", "NA", "N/A"}:
            return None
        upper = text.upper()
        if upper in COMPASS_TO_DEGREES:
            return COMPASS_TO_DEGREES[upper]
        return val

    return pd.to_numeric(series.map(_conv), errors="coerce")


@dataclass
class ValidationResult:
    """Holds validation outcome, errors, warnings, and summary metrics."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing_counts: dict[str, int] = field(default_factory=dict)


def validate_mapped_dataframe(
    df: pd.DataFrame,
    canonical_units: dict[str, str],
    sheet_name: str,
) -> ValidationResult:
    """
    Validate required columns, timestamps, numeric data types, units,
    missing values, and physical measurement ranges.
    """
    errors: list[str] = []
    warnings: list[str] = []
    missing_counts: dict[str, int] = {}

    if df.empty:
        errors.append(f"[{sheet_name}] Worksheet contains zero data rows.")
        return ValidationResult(is_valid=False, errors=errors, warnings=warnings)

    # 1. Required timestamp validation
    has_timestamp = "timestamp" in df.columns
    has_date_time = "date" in df.columns and "time" in df.columns
    if not has_timestamp and not has_date_time:
        errors.append(
            f"[{sheet_name}] Missing required timestamp column (expected 'timestamp' or 'date' + 'time')."
        )
    else:
        ts_series = parse_timestamps(df)
        invalid_ts = int(ts_series.isna().sum())
        if invalid_ts == len(df):
            errors.append(f"[{sheet_name}] All timestamp values are invalid or unparseable.")
        elif invalid_ts > 0:
            errors.append(
                f"[{sheet_name}] Found {invalid_ts} row(s) with missing or invalid timestamp values."
            )

    # 2. Required core meteorological measurements (at least one must exist)
    core_met_cols = [c for c in ("wind_speed", "wind_direction", "temperature") if c in df.columns]
    if not core_met_cols:
        errors.append(
            f"[{sheet_name}] No core meteorological columns mapped "
            f"(expected at least one of: wind_speed, wind_direction, temperature)."
        )

    # 3. Validate units
    for col, unit in canonical_units.items():
        if col in SUPPORTED_UNITS and unit.strip().lower() not in SUPPORTED_UNITS[col]:
            errors.append(
                f"[{sheet_name}] Unsupported unit '{unit}' for column '{col}'. "
                f"Supported: {sorted(SUPPORTED_UNITS[col])}"
            )

    # 4. Validate numeric data types, missing values, and physical ranges
    numeric_candidates = [
        "temperature", "humidity", "pressure", "wind_speed",
        "wind_direction", "rainfall", "cloud_cover", "height",
        "sigma_theta", "sigma_w",
    ]
    missing_tokens = {"", "--", "---", "na", "n/a", "nan", "null"}

    for col in numeric_candidates:
        if col not in df.columns:
            continue

        raw_series = df[col]
        str_series = raw_series.astype(str).str.strip().str.lower()
        non_null_mask = raw_series.notna() & (~str_series.isin(missing_tokens))

        if col == "wind_direction":
            coerced = normalize_wind_direction_series(raw_series)
        else:
            cleaned = raw_series.where(non_null_mask, None)
            coerced = pd.to_numeric(cleaned, errors="coerce")

        bad_type_mask = non_null_mask & coerced.isna()
        bad_type_count = int(bad_type_mask.sum())
        if bad_type_count > 0:
            sample_rows = [int(i) + 2 for i in df.index[bad_type_mask][:5]]
            errors.append(
                f"[{sheet_name}] Column '{col}' has {bad_type_count} non-numeric value(s) "
                f"(sample rows: {sample_rows})."
            )

        missing_count = int((~non_null_mask).sum())
        if missing_count > 0:
            missing_counts[col] = missing_count
            if missing_count == len(df):
                warnings.append(
                    f"[{sheet_name}] Column '{col}' is 100% empty; AERMET missing codes will be written."
                )
            else:
                warnings.append(
                    f"[{sheet_name}] Column '{col}' has {missing_count} missing value(s); "
                    "missing codes will be preserved (never invented)."
                )

        if col in PHYSICAL_RANGES:
            low, high = PHYSICAL_RANGES[col]
            out_of_range = coerced.dropna()[(coerced.dropna() < low) | (coerced.dropna() > high)]
            if not out_of_range.empty:
                errors.append(
                    f"[{sheet_name}] Column '{col}' has {len(out_of_range)} value(s) outside "
                    f"valid range [{low}, {high}]."
                )

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        missing_counts=missing_counts,
    )
