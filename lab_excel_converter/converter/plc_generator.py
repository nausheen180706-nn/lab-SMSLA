"""AERMOD/AERMET Profile (.plc) file generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from converter.validator import COMPASS_TO_DEGREES, parse_timestamps

MISSING_HEIGHT = 999.0
MISSING_WD = 999.0
MISSING_WS = 999.00
MISSING_TEMP_C = 99.0
MISSING_SIGMA_THETA = 99.0
MISSING_SIGMA_W = 99.00


def _to_float(val: Any) -> float | None:
    if pd.isna(val):
        return None
    text = str(val).strip()
    if text.lower() in {"", "--", "---", "na", "n/a", "nan", "null"}:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _to_wind_direction(val: Any) -> float | None:
    if pd.isna(val):
        return None
    text = str(val).strip()
    if text.upper() in COMPASS_TO_DEGREES:
        return COMPASS_TO_DEGREES[text.upper()]
    return _to_float(val)


def _convert_temp_to_celsius(val: float | None, unit: str | None) -> float:
    if val is None:
        return MISSING_TEMP_C
    u = (unit or "c").strip().lower()
    if u in {"k", "kelvin"}:
        return val - 273.15
    if u in {"f", "°f", "fahrenheit"}:
        return (val - 32.0) * 5.0 / 9.0
    return val


def _convert_wind_speed_to_mps(val: float | None, unit: str | None) -> float:
    if val is None:
        return MISSING_WS
    u = (unit or "m/s").strip().lower()
    if u in {"km/h", "kmh", "kph"}:
        return val / 3.6
    if u == "mph":
        return val * 0.44704
    if u in {"knots", "kt"}:
        return val * 0.514444
    return val


def generate_plc_file(
    df: pd.DataFrame,
    output_path: Path,
    units: dict[str, str] | None = None,
) -> Path:
    """
    Generate an AERMOD/AERMET-compatible profile (.plc) file from a validated DataFrame.
    Preserves measurement accuracy and uses standard AERMET missing indicators.
    """
    units = units or {}
    timestamps = parse_timestamps(df)

    lines: list[str] = []

    for idx, row in df.iterrows():
        ts = timestamps.iloc[idx]
        yr = ts.year % 100
        mo = ts.month
        dy = ts.day
        hr = ts.hour + 1  # AERMET 1-24 hour convention

        height = _to_float(row.get("height"))
        height_val = height if height is not None else MISSING_HEIGHT
        top_flag = 1

        wd = _to_wind_direction(row.get("wind_direction"))
        wd_val = wd if wd is not None else MISSING_WD

        ws = _convert_wind_speed_to_mps(_to_float(row.get("wind_speed")), units.get("wind_speed"))
        temp_c = _convert_temp_to_celsius(_to_float(row.get("temperature")), units.get("temperature"))

        sig_t = _to_float(row.get("sigma_theta"))
        sig_t_val = sig_t if sig_t is not None else MISSING_SIGMA_THETA

        sig_w = _to_float(row.get("sigma_w"))
        sig_w_val = sig_w if sig_w is not None else MISSING_SIGMA_W

        lines.append(
            f" {yr:2d} {mo:2d} {dy:2d} {hr:2d} "
            f"{height_val:7.1f} {top_flag:1d} "
            f"{wd_val:7.1f} {ws:7.2f} {temp_c:7.1f} "
            f"{sig_t_val:7.1f} {sig_w_val:7.2f}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
