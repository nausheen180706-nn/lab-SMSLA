"""AERMOD/AERMET Surface (.sfc) file generator."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from converter.validator import COMPASS_TO_DEGREES, parse_timestamps


# Official AERMET missing-value indicators (never invent unmeasured values)
MISSING_H = -999.0
MISSING_USTAR = -9.000
MISSING_WSTAR = -9.000
MISSING_VPTG = -9.000
MISSING_ZI = -999
MISSING_L = -99999.0
MISSING_Z0 = -9.000
MISSING_B0 = -9.00
MISSING_R = -9.00
MISSING_WS = 999.00
MISSING_WD = 999.0
MISSING_ZREF = 999.0
MISSING_TEMP_K = 999.0
MISSING_ZTEMP = 999.0
MISSING_PCODE = 9999
MISSING_PRECIP = 999.00
MISSING_RH = 999
MISSING_PRESS = 9999
MISSING_CCVR = 99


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


def _convert_temp_to_kelvin(val: float | None, unit: str | None) -> float:
    if val is None:
        return MISSING_TEMP_K
    u = (unit or "c").strip().lower()
    if u in {"k", "kelvin"}:
        return val
    if u in {"f", "°f", "fahrenheit"}:
        return (val - 32.0) * 5.0 / 9.0 + 273.15
    return val + 273.15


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


def _convert_pressure_to_mb(val: float | None, unit: str | None) -> float:
    if val is None:
        return float(MISSING_PRESS)
    u = (unit or "hpa").strip().lower()
    if u == "pa":
        return val / 100.0
    if u == "kpa":
        return val * 10.0
    if u == "atm":
        return val * 1013.25
    if u in {"mm hg", "mmhg"}:
        return val * 1.3332239
    return val


def _convert_precip_to_mm(val: float | None, unit: str | None) -> float:
    if val is None:
        return MISSING_PRECIP
    u = (unit or "mm").strip().lower()
    if u == "cm":
        return val * 10.0
    if u in {"in", "inch"}:
        return val * 25.4
    return val


def _aggregate_hourly_for_sfc(
    df: pd.DataFrame,
    units: dict[str, str],
) -> tuple[pd.DataFrame, pd.Series]:
    """Aggregate sub-hourly observations into hourly records to match AERMET hourly SFC."""
    work = df.copy()
    work["_ts"] = parse_timestamps(work)
    work["_hour_bucket"] = work["_ts"].dt.floor("h")

    # If already 1 row per hour, preserve exact row order and values
    if len(work) == work["_hour_bucket"].nunique():
        return work, work["_ts"]

    rows: list[dict[str, Any]] = []
    for hour_ts, grp in work.groupby("_hour_bucket", sort=True):
        row_out: dict[str, Any] = {"_ts": hour_ts}
        for col in (
            "sensible_heat_flux",
            "friction_velocity",
            "mixing_height",
            "monin_obukhov_length",
            "surface_roughness",
            "wind_speed",
            "height",
            "temperature",
            "humidity",
            "pressure",
            "cloud_cover",
        ):
            if col in grp.columns:
                vals = pd.to_numeric(grp[col], errors="coerce").dropna()
                row_out[col] = float(vals.mean()) if not vals.empty else None
        if "wind_direction" in grp.columns:
            wd_vals = [w for w in (_to_wind_direction(v) for v in grp["wind_direction"]) if w is not None]
            row_out["wind_direction"] = sum(wd_vals) / len(wd_vals) if wd_vals else None
        if "rainfall" in grp.columns:
            r_vals = pd.to_numeric(grp["rainfall"], errors="coerce").dropna()
            row_out["rainfall"] = float(r_vals.sum()) if not r_vals.empty else None
        rows.append(row_out)

    agg_df = pd.DataFrame(rows)
    return agg_df, agg_df["_ts"]


def generate_sfc_file(
    df: pd.DataFrame,
    output_path: Path,
    units: dict[str, str] | None = None,
    station_header: str | None = None,
    station_meta: dict[str, Any] | None = None,
    aggregate_hourly: bool = False,
    epa_format: bool = False,
) -> Path:
    """
    Generate an AERMOD/AERMET-compatible .sfc file from a validated DataFrame.
    Preserves measurement accuracy and uses standard AERMET missing indicators.
    When epa_format=True, emits EPA AERMET v26135 format (4-digit year, VERSION 26135 header,
    configured surface characteristics/anemometer height, and NAD-OS/NoSubs trailing flags).
    """
    units = units or {}
    if aggregate_hourly:
        agg_df, timestamps = _aggregate_hourly_for_sfc(df, units)
    else:
        agg_df = df
        timestamps = parse_timestamps(df)

    meta = station_meta or {}
    if station_header is None:
        if epa_format or station_meta:
            lat = str(meta.get("latitude", "0.000N")).lstrip("0") or "0.000N"
            if lat.startswith("."):
                lat = "0" + lat
            lon = str(meta.get("longitude", "0.000E")).lstrip("0") or "0.000E"
            if lon.startswith("."):
                lon = "0" + lon
            sid = str(meta.get("site_id", "99999"))
            station_header = (
                f"   {lat:>7}   {lon:>8}          "
                f"UA_ID:           SF_ID:           OS_ID: {sid:<5}        VERSION: 26135    CCVR_Sub TEMP_Sub  "
            )
        else:
            station_header = "   00.000N   000.000E          UA_ID:    99999  SF_ID:    99999  OS_ID:    99999  VERSION: 21112"

    lines = [station_header]
    default_zref = float(meta["anemometer_height_m"]) if "anemometer_height_m" in meta else None
    default_z0 = float(meta["surface_roughness_m"]) if "surface_roughness_m" in meta else None
    default_b0 = float(meta["bowen_ratio"]) if "bowen_ratio" in meta else None

    for idx, row in agg_df.iterrows():
        ts = timestamps.iloc[idx]
        yr = ts.year if epa_format else (ts.year % 100)
        mo = ts.month
        dy = ts.day
        jdy = ts.day_of_year
        hr = ts.hour + 1  # AERMET uses 1-24 hour convention

        h0 = _to_float(row.get("sensible_heat_flux"))
        ustar = _to_float(row.get("friction_velocity"))
        zi = _to_float(row.get("mixing_height"))
        l_val = _to_float(row.get("monin_obukhov_length"))
        z0 = _to_float(row.get("surface_roughness"))
        if z0 is None and epa_format:
            z0 = default_z0
        b0 = default_b0 if epa_format and default_b0 is not None else MISSING_B0
        r_val = 1.00 if epa_format else MISSING_R

        ws = _convert_wind_speed_to_mps(_to_float(row.get("wind_speed")), units.get("wind_speed"))
        wd = _to_wind_direction(row.get("wind_direction"))
        wd_val = wd if wd is not None else MISSING_WD
        zref = _to_float(row.get("height"))
        if zref is None and epa_format:
            zref = default_zref
        zref_val = zref if zref is not None else MISSING_ZREF

        temp_k = _convert_temp_to_kelvin(_to_float(row.get("temperature")), units.get("temperature"))
        ztemp_val = zref if zref is not None else MISSING_ZTEMP

        precip_raw = _to_float(row.get("rainfall"))
        precip = _convert_precip_to_mm(precip_raw, units.get("rainfall"))
        if epa_format and (precip_raw is None or precip <= 0):
            pcode = MISSING_PCODE
            precip = -9.00
        else:
            pcode = MISSING_PCODE if precip_raw is None else (11 if precip > 0 else 0)

        rh = _to_float(row.get("humidity"))
        rh_val = int(round(rh)) if rh is not None else MISSING_RH

        press = _convert_pressure_to_mb(_to_float(row.get("pressure")), units.get("pressure"))
        press_val = int(round(press)) if press != float(MISSING_PRESS) else MISSING_PRESS

        ccvr = _to_float(row.get("cloud_cover"))
        ccvr_val = int(round(ccvr)) if ccvr is not None else MISSING_CCVR

        yr_str = f"{yr:4d}" if epa_format else f" {yr:2d}"
        trailing = " NAD-OS  NoSubs   " if epa_format else ""
        lines.append(
            f"{yr_str} {mo:2d} {dy:2d} {jdy:3d} {hr:2d} "
            f"{(h0 if h0 is not None else MISSING_H):6.1f} "
            f"{(ustar if ustar is not None else MISSING_USTAR):6.3f} "
            f"{MISSING_WSTAR:6.3f} {MISSING_VPTG:6.3f} "
            f"{(int(round(zi)) if zi is not None else MISSING_ZI):5d} "
            f"{(int(round(zi)) if zi is not None else MISSING_ZI):5d} "
            f"{(l_val if l_val is not None else MISSING_L):8.1f} "
            f"{(z0 if z0 is not None else MISSING_Z0):6.4f} "
            f"{b0:6.2f} {r_val:6.2f} "
            f"{ws:7.2f} {wd_val:6.1f} {zref_val:6.1f} {temp_k:6.1f} {ztemp_val:6.1f} "
            f"{pcode:5d} {precip:6.2f} {rh_val:5d} {press_val:5d} {ccvr_val:5d}{trailing}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
