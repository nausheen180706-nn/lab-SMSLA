"""AERMOD/AERMET Profile (.plc) file generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from converter.sfc_generator import _aggregate_hourly_for_sfc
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
    default_height: float | None = 10.0,
) -> Path:
    """
    Generate an AERMOD/AERMET-compatible profile (.plc/.pfl) file from a validated DataFrame.
    Aggregates sub-hourly observations into hourly profile records, preserves genuine
    multi-level heights with top_flag=1 only on the highest level per hour, and uses
    documented AERMET Table C-5 missing-value indicators.
    """
    units = units or {}

    # Check if genuine multi-level heights exist
    has_multi_level = (
        "height" in df.columns
        and df["height"].dropna().nunique() > 1
    )

    lines: list[str] = []

    if has_multi_level:
        work = df.copy()
        work["_ts"] = parse_timestamps(work)
        work["_hour_bucket"] = work["_ts"].dt.floor("h")
        for hour_ts, hour_grp in work.groupby("_hour_bucket", sort=True):
            # Group by height within each hour
            levels: list[tuple[float, pd.DataFrame]] = []
            for h_val, h_grp in hour_grp.groupby("height", sort=True):
                h_num = _to_float(h_val)
                if h_num is not None:
                    levels.append((h_num, h_grp))
            levels.sort(key=lambda x: x[0])
            for level_idx, (h_num, h_grp) in enumerate(levels):
                agg_df, agg_ts = _aggregate_hourly_for_sfc(h_grp, units)
                row = agg_df.iloc[0]
                ts = agg_ts.iloc[0]
                top_flag = 1 if level_idx == len(levels) - 1 else 0
                lines.append(_format_plc_line(ts, row, h_num, top_flag, units))
    else:
        agg_df, timestamps = _aggregate_hourly_for_sfc(df, units)
        for idx, row in agg_df.iterrows():
            ts = timestamps.iloc[idx]
            height = _to_float(row.get("height"))
            height_val = height if height is not None else (default_height if default_height is not None else MISSING_HEIGHT)
            lines.append(_format_plc_line(ts, row, height_val, 1, units))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def _format_plc_line(
    ts: pd.Timestamp,
    row: pd.Series,
    height_val: float,
    top_flag: int,
    units: dict[str, str],
) -> str:
    yr = ts.year % 100
    mo = ts.month
    dy = ts.day
    hr = ts.hour + 1  # AERMET 1-24 hour convention

    wd = _to_wind_direction(row.get("wind_direction"))
    wd_val = wd if wd is not None else MISSING_WD

    ws = _convert_wind_speed_to_mps(_to_float(row.get("wind_speed")), units.get("wind_speed"))
    temp_c = _convert_temp_to_celsius(_to_float(row.get("temperature")), units.get("temperature"))

    sig_t = _to_float(row.get("sigma_theta"))
    sig_t_val = sig_t if sig_t is not None else MISSING_SIGMA_THETA

    sig_w = _to_float(row.get("sigma_w"))
    sig_w_val = sig_w if sig_w is not None else MISSING_SIGMA_W

    return (
        f" {yr:2d} {mo:2d} {dy:2d} {hr:2d} "
        f"{height_val:7.1f} {top_flag:1d} "
        f"{wd_val:7.1f} {ws:7.2f} {temp_c:7.1f} "
        f"{sig_t_val:7.1f} {sig_w_val:7.2f}"
    )
