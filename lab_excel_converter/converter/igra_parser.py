"""NOAA IGRA v2 upper-air sounding parser and validator."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class IgraSummary:
    station_id: str
    latitude: str
    longitude: str
    sounding_count: int
    start_date: str | None
    end_date: str | None
    available_dates: list[str] = field(default_factory=list)
    utc_hours: list[int] = field(default_factory=list)
    total_levels: int = 0
    valid_temp_levels: int = 0
    valid_rh_levels: int = 0
    valid_wd_levels: int = 0
    valid_ws_levels: int = 0
    missing_variables: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "station_id": self.station_id,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "sounding_count": self.sounding_count,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "available_dates": self.available_dates,
            "utc_hours": self.utc_hours,
            "total_levels": self.total_levels,
            "valid_temp_levels": self.valid_temp_levels,
            "valid_rh_levels": self.valid_rh_levels,
            "valid_wd_levels": self.valid_wd_levels,
            "valid_ws_levels": self.valid_ws_levels,
            "missing_variables": self.missing_variables,
        }


def _fmt_coord(raw_val: int, pos_hemi: str, neg_hemi: str) -> str:
    deg = abs(raw_val) / 10000.0
    hemi = pos_hemi if raw_val >= 0 else neg_hemi
    return f"{deg:.4f}{hemi}"


def parse_igra_file(path: Path) -> IgraSummary:
    """Parse an extracted NOAA IGRA v2 data file and summarize its soundings."""
    station_id = ""
    lat_str = "0.0000N"
    lon_str = "0.0000E"
    dates: set[str] = set()
    hours: set[int] = set()
    sounding_count = 0
    total_levels = 0
    valid_temp = 0
    valid_rh = 0
    valid_wd = 0
    valid_ws = 0

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("#"):
                # IGRA v2 header: #ID YYYY MM DD HH RELTIME NUMLEV P_SRC NP_SRC LAT LON
                parts = line[1:].split()
                if len(parts) >= 5:
                    station_id = parts[0]
                    yr, mo, dy, hr = parts[1], parts[2], parts[3], parts[4]
                    dates.add(f"{yr}-{mo}-{dy}")
                    try:
                        hours.add(int(hr))
                    except ValueError:
                        pass
                    sounding_count += 1
                    if len(parts) >= 11:
                        try:
                            lat_str = _fmt_coord(int(parts[9]), "N", "S")
                            lon_str = _fmt_coord(int(parts[10]), "E", "W")
                        except ValueError:
                            pass
            elif len(line) >= 50:
                total_levels += 1
                # Fixed-width IGRA v2 level fields
                # TEMP: cols 22-27 (0-indexed 22:27), RH: 34:39, WDIR: 40:45, WSPD: 46:51
                try:
                    if int(line[22:27]) != -9999:
                        valid_temp += 1
                except ValueError:
                    pass
                try:
                    if int(line[34:39]) != -9999:
                        valid_rh += 1
                except ValueError:
                    pass
                try:
                    if int(line[40:45]) != -9999:
                        valid_wd += 1
                except ValueError:
                    pass
                try:
                    if int(line[46:51]) != -9999:
                        valid_ws += 1
                except ValueError:
                    pass

    sorted_dates = sorted(dates)
    missing: list[str] = []
    if valid_temp == 0:
        missing.append("temperature")
    if valid_rh == 0:
        missing.append("humidity")
    if valid_wd == 0:
        missing.append("wind_direction")
    if valid_ws == 0:
        missing.append("wind_speed")

    return IgraSummary(
        station_id=station_id or path.stem.split("-")[0],
        latitude=lat_str,
        longitude=lon_str,
        sounding_count=sounding_count,
        start_date=sorted_dates[0] if sorted_dates else None,
        end_date=sorted_dates[-1] if sorted_dates else None,
        available_dates=sorted_dates,
        utc_hours=sorted(hours),
        total_levels=total_levels,
        valid_temp_levels=valid_temp,
        valid_rh_levels=valid_rh,
        valid_wd_levels=valid_wd,
        valid_ws_levels=valid_ws,
        missing_variables=missing,
    )
