"""DEM terrain dataset discovery, GeoTIFF/DEM metadata inspection, coverage validation, and AERMAP staging."""

from __future__ import annotations

import logging
import math
import struct
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

SUPPORTED_DEM_EXTENSIONS = {".tif", ".tiff", ".dem"}
_COMPRESSION_NAMES = {
    1: "NONE (Uncompressed)",
    5: "LZW",
    7: "JPEG",
    8: "DEFLATE",
    32773: "PACKBITS",
}


def discover_dem_files(terrain_dir: Path) -> list[dict[str, Any]]:
    """Discover DEM/GeoTIFF files inside AERMAP/terrain_data/."""
    if not terrain_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for p in sorted(terrain_dir.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() not in SUPPORTED_DEM_EXTENSIONS:
            continue
        rel = str(p.relative_to(terrain_dir)).replace("\\", "/")
        is_viz = rel.lower().startswith("viz/") or any(
            k in p.name.lower() for k in ("aspect", "hillshade", "slope", "color-relief")
        )
        items.append({
            "name": p.name,
            "relative_path": rel,
            "full_path": str(p),
            "extension": p.suffix.lower(),
            "size_bytes": p.stat().st_size,
            "role": "visualization_derivative" if is_viz else "elevation_dem",
        })
    return items


def _read_tiff_tags(path: Path) -> dict[int, Any]:
    with path.open("rb") as f:
        hdr = f.read(8)
        if len(hdr) < 8 or hdr[:2] not in {b"II", b"MM"}:
            raise ValueError(f"Not a valid TIFF/GeoTIFF file: {path.name}")
        endian = "<" if hdr[:2] == b"II" else ">"
        ifd_off = struct.unpack(endian + "I", hdr[4:8])[0]
        f.seek(ifd_off)
        n = struct.unpack(endian + "H", f.read(2))[0]
        tags: dict[int, Any] = {}
        type_sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}
        for _ in range(n):
            tag, typ, cnt, val_off = struct.unpack(endian + "HHII", f.read(12))
            sz = type_sizes.get(typ, 1) * cnt
            pos = f.tell()
            if sz <= 4:
                raw = struct.pack(endian + "I", val_off)[:sz]
            else:
                f.seek(val_off)
                raw = f.read(sz)
            f.seek(pos)
            if typ == 3:
                vals: Any = struct.unpack(endian + "H" * cnt, raw)
            elif typ == 4:
                vals = struct.unpack(endian + "I" * cnt, raw)
            elif typ == 12:
                vals = struct.unpack(endian + "d" * cnt, raw)
            elif typ == 2:
                vals = raw.decode("ascii", errors="ignore").rstrip("\x00")
            else:
                vals = raw
            tags[tag] = vals
        return tags


def inspect_dem_metadata(dem_path: Path, sample_elevation: bool = False) -> dict[str, Any]:
    """Extract DEM format, CRS, extent, resolution, compression, nodata, and elevation stats."""
    if not dem_path.exists() or not dem_path.is_file():
        return {"exists": False, "readable": False, "error": f"DEM file not found: {dem_path}"}

    ext = dem_path.suffix.lower()
    if ext not in SUPPORTED_DEM_EXTENSIONS:
        return {
            "exists": True,
            "readable": False,
            "format": ext,
            "error": f"Unsupported DEM format '{ext}'. Supported: {sorted(SUPPORTED_DEM_EXTENSIONS)}",
        }

    if ext == ".dem":
        header_line = dem_path.read_text(encoding="ascii", errors="ignore")[:144]
        return {
            "exists": True,
            "readable": bool(header_line.strip()),
            "file_name": dem_path.name,
            "file_path": str(dem_path),
            "format": "USGS_DEM",
            "datatype": "DEM",
            "compression": "NONE",
            "aermap_ready": True,
            "crs": "USGS DEM Native",
            "horizontal_units": "meters_or_arcseconds",
            "vertical_units": "meters",
        }

    try:
        tags = _read_tiff_tags(dem_path)
    except Exception as exc:
        return {"exists": True, "readable": False, "error": f"Failed to read GeoTIFF header: {exc}"}

    width = int(tags.get(256, (0,))[0])
    height = int(tags.get(257, (0,))[0])
    comp_code = int(tags.get(259, (1,))[0])
    comp_name = _COMPRESSION_NAMES.get(comp_code, f"CODE_{comp_code}")
    bps = list(tags.get(258, ()))
    spp = int(tags.get(277, (1,))[0])
    scale = tags.get(33550)
    tie = tags.get(33922)
    geo_ascii = str(tags.get(34737, "")).strip("| ")
    nodata = str(tags.get(42113, "")).strip()
    gkeys = list(tags.get(34735, ()))

    epsg = None
    for idx in range(4, len(gkeys) - 3, 4):
        if gkeys[idx] in (2048, 3072):
            epsg = int(gkeys[idx + 3])
            break

    bounds = None
    resolution_deg = None
    resolution_m_approx = None
    if scale and tie and len(scale) >= 2 and len(tie) >= 5:
        dx, dy = float(scale[0]), float(scale[1])
        min_lon = float(tie[3])
        max_lat = float(tie[4])
        max_lon = min_lon + width * dx
        min_lat = max_lat - height * dy
        bounds = {
            "min_lon": round(min_lon, 6),
            "max_lon": round(max_lon, 6),
            "min_lat": round(min_lat, 6),
            "max_lat": round(max_lat, 6),
        }
        resolution_deg = {"dx": dx, "dy": dy}
        if epsg == 4326 or dx < 0.01:
            resolution_m_approx = round(dx * 111320.0, 2)

    elev_stats = None
    if sample_elevation and spp == 1:
        try:
            import tifffile  # type: ignore

            with tifffile.TiffFile(dem_path) as tf:
                arr = tf.pages[0].asarray()
                step = max(1, min(arr.shape[0], arr.shape[1]) // 256)
                sub = arr[::step, ::step].astype(np.float64)
                valid = sub[np.isfinite(sub)]
                if nodata:
                    try:
                        nd = float(nodata)
                        valid = valid[valid != nd]
                    except ValueError:
                        pass
                if valid.size > 0:
                    elev_stats = {
                        "min_m": round(float(valid.min()), 2),
                        "max_m": round(float(valid.max()), 2),
                        "mean_m": round(float(valid.mean()), 2),
                        "sampled": True,
                    }
        except Exception as exc:
            logger.warning("Elevation sampling unavailable for %s: %s", dem_path.name, exc)

    aermap_ready = comp_code == 1 and spp == 1
    warnings: list[str] = []
    if comp_code != 1:
        warnings.append(
            f"GeoTIFF uses {comp_name} compression; EPA AERMAP requires uncompressed GeoTIFF (COMPRESS=NONE)."
        )
    if spp != 1:
        warnings.append(f"GeoTIFF has {spp} bands/samples per pixel; elevation DEM must be single-band (spp=1).")

    return {
        "exists": True,
        "readable": True,
        "file_name": dem_path.name,
        "file_path": str(dem_path),
        "size_bytes": dem_path.stat().st_size,
        "format": "GeoTIFF",
        "datatype": "NED",
        "width": width,
        "height": height,
        "bits_per_sample": bps,
        "samples_per_pixel": spp,
        "compression_code": comp_code,
        "compression": comp_name,
        "aermap_ready": aermap_ready,
        "crs": f"EPSG:{epsg} ({geo_ascii})" if epsg else (geo_ascii or "Unknown"),
        "epsg": epsg,
        "horizontal_units": "degrees" if (epsg == 4326 or (scale and scale[0] < 0.01)) else "meters",
        "vertical_units": "meters",
        "vertical_datum": "EGM2008 / WGS84 (COP30)" if "cop30" in str(dem_path).lower() else "Unknown",
        "nodata": nodata or "None",
        "bounds": bounds,
        "resolution_deg": resolution_deg,
        "resolution_m_approx": resolution_m_approx,
        "elevation_stats": elev_stats,
        "warnings": warnings,
    }


def utm_to_latlon(easting: float, northing: float, zone: int, northern: bool = True) -> tuple[float, float]:
    """Convert UTM (WGS84) easting/northing to (lat, lon) in degrees for coverage checks."""
    a = 6378137.0
    e2 = 0.00669437999014
    k0 = 0.9996
    x = easting - 500000.0
    y = northing if northern else northing - 10000000.0
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)

    m = y / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
    )
    n1 = a / math.sqrt(1 - e2 * math.sin(phi1) ** 2)
    t1 = math.tan(phi1) ** 2
    c1 = (e2 / (1 - e2)) * math.cos(phi1) ** 2
    r1 = a * (1 - e2) / ((1 - e2 * math.sin(phi1) ** 2) ** 1.5)
    d = x / (n1 * k0)

    lat = phi1 - (n1 * math.tan(phi1) / r1) * (
        d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * (e2 / (1 - e2))) * d**4 / 24
    )
    lon = lon0 + (d - (1 + 2 * t1 + c1) * d**3 / 6) / math.cos(phi1)
    return math.degrees(lat), math.degrees(lon)


def check_points_in_dem_bounds(
    points_utm: list[tuple[float, float]],
    zone: int,
    meta: dict[str, Any],
) -> tuple[bool, list[str]]:
    """Verify whether UTM coordinates fall within a GeoTIFF DEM's geographic extent."""
    bounds = meta.get("bounds")
    if not bounds or not points_utm:
        return True, []
    issues: list[str] = []
    for idx, (e, n) in enumerate(points_utm, start=1):
        lat, lon = utm_to_latlon(e, n, zone)
        if not (bounds["min_lat"] <= lat <= bounds["max_lat"] and bounds["min_lon"] <= lon <= bounds["max_lon"]):
            issues.append(
                f"Point {idx} UTM ({e}, {n}) -> ({lat:.4f}N, {lon:.4f}E) is outside DEM bounds "
                f"[{bounds['min_lat']}..{bounds['max_lat']}N, {bounds['min_lon']}..{bounds['max_lon']}E]."
            )
    return len(issues) == 0, issues


def prepare_uncompressed_dem_tile(
    dem_path: Path,
    out_path: Path,
    bounds_deg: tuple[float, float, float, float] | None = None,
) -> Path:
    """
    Convert a compressed GeoTIFF (e.g. LZW) to an uncompressed GeoTIFF (COMPRESS=NONE)
    for EPA AERMAP, optionally cropping to (min_lon, min_lat, max_lon, max_lat).
    """
    import tifffile  # type: ignore

    meta = inspect_dem_metadata(dem_path, sample_elevation=False)
    if not meta.get("readable"):
        raise ValueError(meta.get("error", "Unreadable DEM"))
    if meta.get("compression_code") == 1 and bounds_deg is None:
        return dem_path

    with tifffile.TiffFile(dem_path) as tf:
        arr = tf.pages[0].asarray()
        tags = tf.pages[0].tags
        scale = tags["ModelPixelScaleTag"].value
        tie = tags["ModelTiepointTag"].value
        dx, dy = float(scale[0]), float(scale[1])
        origin_lon, origin_lat = float(tie[3]), float(tie[4])

        if bounds_deg is not None:
            min_lon, min_lat, max_lon, max_lat = bounds_deg
            c0 = max(0, int(math.floor((min_lon - origin_lon) / dx)))
            c1 = min(arr.shape[1], int(math.ceil((max_lon - origin_lon) / dx)))
            r0 = max(0, int(math.floor((origin_lat - max_lat) / dy)))
            r1 = min(arr.shape[0], int(math.ceil((origin_lat - min_lat) / dy)))
            if c1 <= c0 or r1 <= r0:
                raise ValueError("Requested crop bounds do not overlap the DEM raster.")
            arr = arr[r0:r1, c0:c1]
            origin_lon = origin_lon + c0 * dx
            origin_lat = origin_lat - r0 * dy

        out_path.parent.mkdir(parents=True, exist_ok=True)
        extratags = [
            (33550, "d", 3, (dx, dy, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, origin_lon, origin_lat, 0.0), False),
            (34735, "H", len(tags["GeoKeyDirectoryTag"].value), tags["GeoKeyDirectoryTag"].value, False),
        ]
        if "GeoAsciiParamsTag" in tags:
            gascii = tags["GeoAsciiParamsTag"].value
            extratags.append((34737, "s", len(gascii), gascii, False))

        tifffile.imwrite(
            out_path,
            np.ascontiguousarray(arr),
            compression=None,
            photometric="minisblack",
            extratags=extratags,
        )
    return out_path
