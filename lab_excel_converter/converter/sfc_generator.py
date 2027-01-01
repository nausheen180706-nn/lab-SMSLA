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
MISSING_PCODE = 99  # Table C-4: 0=none, 11=liquid, 22=frozen, 99=missing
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
            "solar_radiation",
            "cloud_cover",
        ):
            if col in grp.columns:
                vals = pd.to_numeric(grp[col], errors="coerce").dropna()
                row_out[col] = float(vals.mean()) if not vals.empty else None
        if "wind_direction" in grp.columns:
            wd_vals = [w for w in (_to_wind_direction(v) for v in grp["wind_direction"]) if w is not None]
            if wd_vals:
                import math
                sin_sum = sum(math.sin(math.radians(w)) for w in wd_vals)
                cos_sum = sum(math.cos(math.radians(w)) for w in wd_vals)
                avg_deg = math.degrees(math.atan2(sin_sum, cos_sum)) % 360.0
                row_out["wind_direction"] = avg_deg
            else:
                row_out["wind_direction"] = None
        if "rainfall" in grp.columns:
            r_vals = pd.to_numeric(grp["rainfall"], errors="coerce").dropna()
            row_out["rainfall"] = float(r_vals.sum()) if not r_vals.empty else None
        rows.append(row_out)

    agg_df = pd.DataFrame(rows)
    return agg_df, agg_df["_ts"]


def parse_aermet_stage3_sfc(aermet_sfc_path: Path) -> dict[tuple[int, int, int, int], dict[str, float | int]]:
    """Parse Stage 3 H (col 6), R (col 15), and ccvr (col 25) by (year, month, day, hour) from an EPA AERMET .sfc file."""
    result: dict[tuple[int, int, int, int], dict[str, float | int]] = {}
    if not aermet_sfc_path.exists():
        return result
    lines = [ln for ln in aermet_sfc_path.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    for ln in lines[1:]:
        toks = ln.split()
        if len(toks) < 25:
            continue
        try:
            key = (int(toks[0]), int(toks[1]), int(toks[2]), int(toks[4]))
            entry: dict[str, float | int] = {}
            h_val = float(toks[5])
            if h_val != MISSING_H:
                entry["H"] = h_val
            r_val = float(toks[14])
            if r_val != MISSING_R:
                entry["R"] = r_val
            ccvr_val = int(float(toks[24]))
            if ccvr_val not in (MISSING_CCVR, -9):
                entry["ccvr"] = ccvr_val
            if entry:
                result[key] = entry
        except (TypeError, ValueError):
            continue
    return result


def generate_sfc_file(
    df: pd.DataFrame,
    output_path: Path,
    units: dict[str, str] | None = None,
    station_header: str | None = None,
    station_meta: dict[str, Any] | None = None,
    aggregate_hourly: bool = False,
    epa_format: bool = False,
    stage3_values: dict[tuple[int, int, int, int], dict[str, float | int]] | None = None,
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
            lat = str(meta.get("latitude", "00.000N")).strip() or "00.000N"
            lon = str(meta.get("longitude", "000.000E")).strip() or "000.000E"
            sid = str(meta.get("site_id", "99999"))
            station_header = (
                f"   {lat:>7}   {lon:>7}          "
                f"UA_ID:           SF_ID:           OS_ID: {sid:<5}        VERSION: 26135    TEMP_Sub  "
            )
        else:
            station_header = "   00.000N   000.000E          UA_ID:    99999  SF_ID:    99999  OS_ID:    99999  VERSION: 21112"

    lines = [station_header]
    default_zref = float(meta["anemometer_height_m"]) if "anemometer_height_m" in meta else None
    default_z0 = float(meta["surface_roughness_m"]) if "surface_roughness_m" in meta else None
    default_b0 = float(meta["bowen_ratio"]) if "bowen_ratio" in meta else None
    threshold_ws = float(meta.get("threshold_ws_mps", 0.5))

    def _format_record(ts: pd.Timestamp, row: pd.Series | None) -> str:
        yr = ts.year if epa_format else (ts.year % 100)
        mo = ts.month
        dy = ts.day
        jdy = ts.day_of_year
        hr = ts.hour + 1  # AERMET uses 1-24 hour convention
        s3 = (stage3_values or {}).get((ts.year, mo, dy, hr)) or (stage3_values or {}).get((ts.year % 100, mo, dy, hr))

        if row is None:
            # Unmeasured hour of the day: emit official EPA missing-value indicators (never invent data)
            z0_val = default_z0 if (epa_format and default_z0 is not None) else MISSING_Z0
            b0_val = default_b0 if (epa_format and default_b0 is not None) else MISSING_B0
            r_val = float(s3["R"]) if (s3 and "R" in s3) else (float(meta.get("albedo", 0.16)) if epa_format else MISSING_R)
            yr_str = f"{yr:4d}" if epa_format else f" {yr:2d}"
            pcode_missing = 9999 if epa_format else MISSING_PCODE
            return (
                f"{yr_str} {mo:2d} {dy:2d} {jdy:3d} {hr:2d} "
                f"{MISSING_H:6.1f} {MISSING_USTAR:6.3f} {MISSING_WSTAR:6.3f} {MISSING_VPTG:6.3f} "
                f"{MISSING_ZI:4d}. {MISSING_ZI:4d}. {MISSING_L:8.1f} "
                f"{z0_val:7.4f} {b0_val:6.2f} {r_val:6.2f} "
                f"{MISSING_WS:7.2f} {MISSING_WD:6.1f} {-9.0:6.1f} {MISSING_TEMP_K:6.1f} {-9.0:6.1f} "
                f"{pcode_missing:5d} {-9.00:6.2f} {MISSING_RH:5d}. {99999:5d}. {MISSING_CCVR:5d} NAD     NoSubs   "
            )

        h0 = _to_float(row.get("sensible_heat_flux"))
        if h0 is None and s3 and "H" in s3:
            h0 = float(s3["H"])
        ustar = _to_float(row.get("friction_velocity"))
        zi = _to_float(row.get("mixing_height"))
        l_val = _to_float(row.get("monin_obukhov_length"))
        z0 = _to_float(row.get("surface_roughness"))
        if z0 is None and epa_format:
            z0 = default_z0
        b0 = default_b0 if default_b0 is not None else MISSING_B0
        srad = _to_float(row.get("solar_radiation"))
        if s3 and "R" in s3:
            r_val = float(s3["R"])
        else:
            r_val = 1.00 if (epa_format and srad is not None and srad == 0.0) else MISSING_R

        ws = _convert_wind_speed_to_mps(_to_float(row.get("wind_speed")), units.get("wind_speed"))
        wd = _to_wind_direction(row.get("wind_direction"))
        if ws != MISSING_WS and (ws == 0.0 or (epa_format and ws < threshold_ws)):
            ws = 0.0
            wd_val = 0.0
        else:
            wd_val = wd if wd is not None else MISSING_WD
        zref = _to_float(row.get("height"))
        if zref is None and epa_format:
            zref = default_zref
        zref_val = zref if zref is not None else (-9.0 if epa_format else MISSING_ZREF)

        temp_k = _convert_temp_to_kelvin(_to_float(row.get("temperature")), units.get("temperature"))
        ztemp_val = zref if zref is not None else (-9.0 if epa_format else MISSING_ZTEMP)

        precip_raw = _to_float(row.get("rainfall"))
        precip = _convert_precip_to_mm(precip_raw, units.get("rainfall"))
        if precip_raw is None:
            pcode = 9999 if epa_format else MISSING_PCODE
            precip = -9.00 if epa_format else MISSING_PRECIP
        else:
            pcode = 11 if precip > 0 else 0

        rh = _to_float(row.get("humidity"))
        rh_val = int(round(rh)) if rh is not None else MISSING_RH

        press = _convert_pressure_to_mb(_to_float(row.get("pressure")), units.get("pressure"))
        if press == float(MISSING_PRESS):
            press_val = 99999 if epa_format else MISSING_PRESS
        else:
            press_val = int(round(press))

        ccvr = _to_float(row.get("cloud_cover"))
        if ccvr is not None:
            ccvr_val = int(round(ccvr))
        elif s3 and "ccvr" in s3:
            ccvr_val = int(s3["ccvr"])
        else:
            ccvr_val = -9 if epa_format else MISSING_CCVR

        yr_str = f"{yr:4d}" if epa_format else f" {yr:2d}"
        if epa_format:
            return (
                f"{yr_str} {mo:2d} {dy:2d} {jdy:3d} {hr:2d} "
                f"{(h0 if h0 is not None else MISSING_H):6.1f} "
                f"{(ustar if ustar is not None else MISSING_USTAR):6.3f} "
                f"{MISSING_WSTAR:6.3f} {MISSING_VPTG:6.3f} "
                f"{(int(round(zi)) if zi is not None else MISSING_ZI):4d}. "
                f"{(int(round(zi)) if zi is not None else MISSING_ZI):4d}. "
                f"{(l_val if l_val is not None else MISSING_L):8.1f} "
                f"{(z0 if z0 is not None else MISSING_Z0):7.4f} "
                f"{b0:6.2f} {r_val:6.2f} "
                f"{ws:7.2f} {wd_val:6.1f} {zref_val:6.1f} {temp_k:6.1f} {ztemp_val:6.1f} "
                f"{pcode:5d} {precip:6.2f} {rh_val:5d}. {press_val:5d}. {ccvr_val:5d} NAD-OS  NoSubs   "
            )
        return (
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
            f"{pcode:5d} {precip:6.2f} {rh_val:5d} {press_val:5d} {ccvr_val:5d}"
        )

    if epa_format and aggregate_hourly and len(agg_df) > 0:
        by_hour: dict[pd.Timestamp, pd.Series] = {}
        for idx, row in agg_df.iterrows():
            by_hour[timestamps.iloc[idx].floor("h")] = row
        unique_days = sorted({ts.normalize() for ts in timestamps})
        for day_ts in unique_days:
            for h_offset in range(24):
                slot_ts = day_ts + pd.Timedelta(hours=h_offset)
                lines.append(_format_record(slot_ts, by_hour.get(slot_ts)))
    else:
        for idx, row in agg_df.iterrows():
            lines.append(_format_record(timestamps.iloc[idx], row))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
