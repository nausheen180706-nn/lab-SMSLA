"""AERMAP executable discovery, control-file staging, subprocess execution, and output validation."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from converter.config_loader import PipelineConfig
from converter.dem_inspector import (
    check_points_in_dem_bounds,
    inspect_dem_metadata,
    prepare_uncompressed_dem_tile,
    utm_to_latlon,
)

logger = logging.getLogger(__name__)

_README_VERSION_RE = re.compile(r"\(dated\s+(\d{5})\)", re.IGNORECASE)
_OUT_VERSION_RE = re.compile(r"AERMAP\s*-\s*VERSION\s+(\d{5})", re.IGNORECASE)
_SUCCESS_RE = re.compile(r"\*\*\*\s*AERMAP\s+Finishes\s+Successfully\s*\*\*\*", re.IGNORECASE)
_FATAL_COUNT_RE = re.compile(r"A\s+Total\s+of\s+(\d+)\s+Fatal\s+Error\s+Message", re.IGNORECASE)
_WARN_COUNT_RE = re.compile(r"A\s+Total\s+of\s+(\d+)\s+Warning\s+Message", re.IGNORECASE)


@dataclass
class AermapTerrainConfig:
    """Terrain and receptor configuration required for an AERMAP run."""

    datatype: str  # "DEM" or "NED"
    datafiles: list[Path]
    anchor_xy: tuple[float, float, float, float, int, int] = (0.0, 0.0, 0.0, 0.0, 17, 0)
    domain_xy: tuple[float, float, int, float, float, int] | None = None
    domain_ll: tuple[float, float, float, float] | None = None
    discrete_receptors: list[tuple[float, float]] = field(default_factory=list)
    grid_cart: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    title: str = "Lab SMSLA AERMAP Terrain Run"


@dataclass
class AermapExecutionResult:
    """Detailed outcome of an AERMAP executable run."""

    executable_path: Path | None
    executable_found: bool
    version: str | None
    status: str  # "SUCCESS", "FAILED", "SKIPPED", "BLOCKED"
    exit_code: int | None = None
    execution_time_sec: float = 0.0
    work_dir: Path | None = None
    inp_path: Path | None = None
    message_out_path: Path | None = None
    receptor_out_path: Path | None = None
    source_out_path: Path | None = None
    debug_files: list[Path] = field(default_factory=list)
    receptor_output_valid: bool = False
    fatal_error_count: int = 0
    warning_count: int = 0
    stdout: str = ""
    stderr: str = ""
    command_args: list[str] = field(default_factory=list)
    started_at_utc: str = ""
    ended_at_utc: str = ""
    inp_preview: str = ""
    dem_metadata: list[dict[str, Any]] = field(default_factory=list)
    verification_report_path: Path | None = None
    missing_requirements: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    log_path: Path | None = None


def discover_aermap_executable(config: PipelineConfig) -> Path | None:
    """Locate aermap.exe from configuration or standard AERMAP/executable directory."""
    candidates = [
        config.aermap_exe,
        config.workspace_root / "AERMAP" / "executable" / "aermap.exe",
        config.workspace_root / "AERMAP" / "AERMAP.exe",
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def inspect_aermap_resources(config: PipelineConfig) -> dict[str, Any]:
    """Inspect available AERMAP user guide and test cases."""
    user_guides = (
        sorted(p.name for p in config.aermap_user_guide_dir.iterdir() if p.is_file())
        if config.aermap_user_guide_dir.exists()
        else []
    )
    test_cases = (
        sorted(p.name for p in config.aermap_test_cases_dir.iterdir())
        if config.aermap_test_cases_dir.exists()
        else []
    )
    return {
        "user_guide_dir": str(config.aermap_user_guide_dir),
        "user_guides": user_guides,
        "test_cases_dir": str(config.aermap_test_cases_dir),
        "test_cases": test_cases,
    }


def detect_aermap_version(config: PipelineConfig) -> str | None:
    """Detect installed AERMAP version from readme or existing output files."""
    readme = config.aermap_exe.parent / "aermap_readme.txt"
    if readme.exists():
        m = _README_VERSION_RE.search(readme.read_text(encoding="utf-8", errors="ignore"))
        if m:
            return m.group(1)

    if config.aermap_working_dir.exists():
        for out_file in config.aermap_working_dir.rglob("*.out"):
            try:
                m = _OUT_VERSION_RE.search(out_file.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    return m.group(1)
            except OSError:
                continue
    return None


def build_aermap_runstream(
    stem: str,
    terrain_cfg: AermapTerrainConfig,
    config: PipelineConfig,
) -> str:
    """Render an AERMAP control runstream (aermap.inp) without executing."""
    nadgrids_dir = str(config.aermap_exe.parent) + "\\"
    xa, ya, xutm, yutm, zutm, nada = terrain_cfg.anchor_xy

    lines = [
        "CO STARTING",
        f"   TITLEONE  {terrain_cfg.title[:68]}",
        f"   DATATYPE  {terrain_cfg.datatype.upper()}",
    ]
    for df_path in terrain_cfg.datafiles:
        lines.append(f'   DATAFILE  "{df_path}"')

    if terrain_cfg.domain_xy is not None:
        xdmin, ydmin, zmin, xdmax, ydmax, zmax = terrain_cfg.domain_xy
        lines.append(f"   DOMAINXY  {xdmin} {ydmin} {zmin} {xdmax} {ydmax} {zmax}")
    elif terrain_cfg.domain_ll is not None:
        lonmin, latmin, lonmax, latmax = terrain_cfg.domain_ll
        lines.append(f"   DOMAINLL  {lonmin} {latmin} {lonmax} {latmax}")

    lines.append(f"   ANCHORXY  {xa} {ya} {xutm} {yutm} {zutm} {nada}")
    lines.append(f'   NADGRIDS  "{nadgrids_dir}"')
    lines.append("   RUNORNOT  RUN")
    lines.append("CO FINISHED")

    if terrain_cfg.sources:
        lines.append("SO STARTING")
        for src in terrain_cfg.sources:
            lines.append(
                f"   LOCATION  {src['id']} {src.get('type', 'POINT')} {src['x']} {src['y']}"
            )
        lines.append("SO FINISHED")

    has_receptors = bool(terrain_cfg.discrete_receptors or terrain_cfg.grid_cart)
    if has_receptors:
        lines.append("RE STARTING")
        if terrain_cfg.grid_cart:
            gc = terrain_cfg.grid_cart
            net_id = gc.get("net_id", "CAR1")
            lines.append(f"   GRIDCART  {net_id} STA")
            lines.append(
                f"             XYINC {gc['x_init']} {gc['x_num']} {gc['x_delta']} "
                f"{gc['y_init']} {gc['y_num']} {gc['y_delta']}"
            )
            lines.append(f"   GRIDCART  {net_id} END")
        for rx, ry in terrain_cfg.discrete_receptors:
            lines.append(f"   DISCCART  {rx} {ry}")
        lines.append("RE FINISHED")

    lines.append("OU STARTING")
    if has_receptors:
        lines.append(f"   RECEPTOR  {stem}_receptors.rou")
    if terrain_cfg.sources:
        lines.append(f"   SOURCLOC  {stem}_sources.sou")
    lines.append("OU FINISHED")
    lines.append("")
    return "\n".join(lines)


def stage_aermap_inputs(
    stem: str,
    terrain_cfg: AermapTerrainConfig,
    config: PipelineConfig,
) -> Path:
    """Build a valid AERMAP control file (aermap.inp) in AERMAP/working/<stem>/."""
    work_dir = config.aermap_working_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)
    inp_path = work_dir / "aermap.inp"
    inp_path.write_text(build_aermap_runstream(stem, terrain_cfg, config), encoding="utf-8")
    return inp_path


def validate_aermap_receptor_output(receptor_path: Path) -> tuple[bool, list[str]]:
    """Validate that an AERMAP receptor output (.rou / .out) contains valid elevation records."""
    issues: list[str] = []
    if not receptor_path.exists() or receptor_path.stat().st_size == 0:
        return False, ["AERMAP receptor output file is missing or empty."]

    lines = receptor_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    data_lines = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("**")]
    if not data_lines:
        return False, ["AERMAP receptor output contains no non-comment records."]

    has_re = any(ln.lstrip().upper().startswith(("RE ", "DISCCART", "GRIDCART", "GRIDPOLR")) for ln in data_lines)
    if not has_re:
        issues.append("AERMAP receptor output does not contain expected RE/DISCCART/GRIDCART records.")

    # Check for missing elevation sentinel (-9999.0)
    missing_elev_count = sum(1 for ln in data_lines if "-9999.0" in ln)
    if missing_elev_count > 0:
        issues.append(f"AERMAP receptor output has {missing_elev_count} record(s) with missing elevation (-9999.0).")

    return len(issues) == 0, issues


def run_aermap(
    stem: str,
    config: PipelineConfig,
    terrain_cfg: AermapTerrainConfig | None = None,
) -> AermapExecutionResult:
    """
    Validate terrain inputs, stage aermap.inp, execute aermap.exe via subprocess,
    and validate generated terrain/receptor outputs.
    """
    exe = discover_aermap_executable(config)
    version = detect_aermap_version(config)

    if exe is None:
        return AermapExecutionResult(
            executable_path=None,
            executable_found=False,
            version=version,
            status="SKIPPED",
            missing_requirements=["aermap.exe not found in AERMAP/executable/"],
        )

    if terrain_cfg is None or not terrain_cfg.datafiles:
        return AermapExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="SKIPPED",
            missing_requirements=[
                "Terrain elevation files (DEM or GeoTIFF NED) and receptor/source coordinates are required to run AERMAP. Weather station CSVs do not contain terrain elevation data."
            ],
        )

    missing_files = [str(p) for p in terrain_cfg.datafiles if not p.exists()]
    if missing_files:
        return AermapExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="FAILED",
            missing_requirements=[f"Terrain data file(s) not found: {missing_files}"],
            issues=[f"Terrain data file(s) not found: {missing_files}"],
        )

    if not terrain_cfg.discrete_receptors and not terrain_cfg.grid_cart and not terrain_cfg.sources:
        return AermapExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="SKIPPED",
            missing_requirements=["At least one receptor or source location is required for AERMAP."],
        )

    dem_metas: list[dict[str, Any]] = []
    zone = int(terrain_cfg.anchor_xy[4]) if len(terrain_cfg.anchor_xy) >= 5 else 44
    pts_utm: list[tuple[float, float]] = list(terrain_cfg.discrete_receptors)
    for src in terrain_cfg.sources:
        pts_utm.append((float(src["x"]), float(src["y"])))

    work_dir = config.aermap_working_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)
    staged_datafiles: list[Path] = []

    for idx, df_path in enumerate(terrain_cfg.datafiles):
        meta = inspect_dem_metadata(df_path, sample_elevation=False)
        dem_metas.append(meta)
        if not meta.get("readable"):
            return AermapExecutionResult(
                executable_path=exe,
                executable_found=True,
                version=version,
                status="FAILED",
                dem_metadata=dem_metas,
                issues=[meta.get("error", f"Unreadable DEM file: {df_path}")],
            )
        in_bounds, cov_issues = check_points_in_dem_bounds(pts_utm, zone, meta)
        if not in_bounds:
            return AermapExecutionResult(
                executable_path=exe,
                executable_found=True,
                version=version,
                status="FAILED",
                dem_metadata=dem_metas,
                issues=cov_issues,
            )
        if meta.get("format") == "GeoTIFF" and meta.get("compression_code", 1) != 1:
            if pts_utm:
                latlons = [utm_to_latlon(e, n, zone) for e, n in pts_utm]
                pad = 0.15
                crop_bounds = (
                    min(ll[1] for ll in latlons) - pad,
                    min(ll[0] for ll in latlons) - pad,
                    max(ll[1] for ll in latlons) + pad,
                    max(ll[0] for ll in latlons) + pad,
                )
            else:
                crop_bounds = None
            uncomp_path = work_dir / f"{stem}_dem_{idx}.tif"
            prepare_uncompressed_dem_tile(df_path, uncomp_path, bounds_deg=crop_bounds)
            staged_datafiles.append(Path(uncomp_path.name))
        else:
            staged_datafiles.append(df_path)

    staged_cfg = AermapTerrainConfig(
        datatype="NED" if any(m.get("format") == "GeoTIFF" for m in dem_metas) else terrain_cfg.datatype,
        datafiles=staged_datafiles,
        anchor_xy=terrain_cfg.anchor_xy,
        domain_xy=terrain_cfg.domain_xy,
        domain_ll=terrain_cfg.domain_ll,
        discrete_receptors=terrain_cfg.discrete_receptors,
        grid_cart=terrain_cfg.grid_cart,
        sources=terrain_cfg.sources,
        title=terrain_cfg.title,
    )

    inp_path = stage_aermap_inputs(stem, staged_cfg, config)
    inp_preview = inp_path.read_text(encoding="utf-8", errors="ignore")
    work_dir = inp_path.parent
    msg_out = work_dir / "aermap.out"
    rec_out = work_dir / f"{stem}_receptors.rou"
    src_out = work_dir / f"{stem}_sources.sou"
    cmd_args = [str(exe)]
    started_utc = datetime.now(timezone.utc).isoformat()

    start_t = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd_args,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=config.aermap_timeout,
        )
        elapsed = round(time.perf_counter() - start_t, 3)
        ended_utc = datetime.now(timezone.utc).isoformat()
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        exit_code = proc.returncode
    except OSError as exc:
        elapsed = round(time.perf_counter() - start_t, 3)
        ended_utc = datetime.now(timezone.utc).isoformat()
        limitation = (
            f"Windows Application Control blocked aermap.exe: {exc}. "
            "aermap.exe is unsigned and blocked under Smart App Control; "
            "provide an Authenticode-signed EPA AERMAP Windows build or an IT-approved WDAC policy."
        )
        return AermapExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="BLOCKED",
            execution_time_sec=elapsed,
            work_dir=work_dir,
            inp_path=inp_path,
            stderr=str(exc),
            command_args=cmd_args,
            started_at_utc=started_utc,
            ended_at_utc=ended_utc,
            inp_preview=inp_preview,
            dem_metadata=dem_metas,
            missing_requirements=[limitation],
            issues=[limitation],
        )
    except subprocess.TimeoutExpired:
        elapsed = round(time.perf_counter() - start_t, 3)
        return AermapExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="FAILED",
            execution_time_sec=elapsed,
            work_dir=work_dir,
            inp_path=inp_path,
            stderr=f"AERMAP timed out after {config.aermap_timeout}s",
            issues=[f"AERMAP timed out after {config.aermap_timeout}s"],
        )

    fatal_count = 0
    warn_count = 0
    has_success_banner = False
    issues: list[str] = []

    if msg_out.exists():
        out_text = msg_out.read_text(encoding="utf-8", errors="ignore")
        m_ver = _OUT_VERSION_RE.search(out_text)
        if m_ver:
            version = m_ver.group(1)
        m_fat = _FATAL_COUNT_RE.search(out_text)
        if m_fat:
            fatal_count = int(m_fat.group(1))
        m_wrn = _WARN_COUNT_RE.search(out_text)
        if m_wrn:
            warn_count = int(m_wrn.group(1))
        has_success_banner = bool(_SUCCESS_RE.search(out_text))

    rec_valid = False
    if rec_out.exists():
        rec_valid, rec_issues = validate_aermap_receptor_output(rec_out)
        issues.extend(rec_issues)

    debug_files = [
        work_dir / name
        for name in ("MAPDETAIL.OUT", "MAPPARAMS.OUT", "DOMDETAIL.OUT")
        if (work_dir / name).exists()
    ]

    if exit_code == 0 and has_success_banner and fatal_count == 0 and (rec_valid or src_out.exists()):
        status = "SUCCESS"
    else:
        status = "FAILED"
        if fatal_count > 0:
            issues.append(f"AERMAP reported {fatal_count} fatal error(s) in {msg_out.name}.")
        elif not has_success_banner:
            issues.append("AERMAP did not report 'AERMAP Finishes Successfully'.")

    config.aermap_logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = config.aermap_logs_dir / f"{stem}_aermap_run.log"
    log_lines = [
        f"AERMAP Execution Log: {stem}",
        f"Executable   : {exe}",
        f"Version      : {version or 'unknown'}",
        f"Status       : {status}",
        f"Exit Code    : {exit_code}",
        f"Duration     : {elapsed:.3f}s",
        f"Work Dir     : {work_dir}",
        f"Fatal Errors : {fatal_count}",
        f"Warnings     : {warn_count}",
        f"Receptor Out : {rec_out} (valid={rec_valid})",
        f"Debug Files  : {[p.name for p in debug_files]}",
        f"Issues       : {issues}",
        "--- STDOUT ---",
        stdout.strip(),
        "--- STDERR ---",
        stderr.strip(),
    ]
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    reports_dir = config.verifier_reports_dir
    reports_dir.mkdir(parents=True, exist_ok=True)
    ver_report_path = reports_dir / f"{stem}_aermap_verification.json"
    ver_payload = {
        "generated_at_utc": ended_utc,
        "stem": stem,
        "aermap_version": version,
        "executable_path": str(exe),
        "dem_inputs": dem_metas,
        "input_configuration": {
            "datatype": staged_cfg.datatype,
            "anchor_xy": list(staged_cfg.anchor_xy),
            "source_count": len(staged_cfg.sources),
            "receptor_count": len(staged_cfg.discrete_receptors),
        },
        "execution_status": status,
        "return_code": exit_code,
        "output_files": {
            "message_out": str(msg_out) if msg_out.exists() else None,
            "receptor_out": str(rec_out) if rec_out.exists() else None,
            "source_out": str(src_out) if src_out.exists() else None,
        },
        "warnings": [f"{warn_count} warning(s) in aermap.out"] if warn_count > 0 else [],
        "errors": issues,
        "verification_result": "PASS" if status == "SUCCESS" else "FAIL",
    }
    ver_report_path.write_text(json.dumps(ver_payload, indent=2), encoding="utf-8")

    return AermapExecutionResult(
        executable_path=exe,
        executable_found=True,
        version=version,
        status=status,
        exit_code=exit_code,
        execution_time_sec=elapsed,
        work_dir=work_dir,
        inp_path=inp_path,
        message_out_path=msg_out if msg_out.exists() else None,
        receptor_out_path=rec_out if rec_out.exists() else None,
        source_out_path=src_out if src_out.exists() else None,
        debug_files=debug_files,
        receptor_output_valid=rec_valid,
        fatal_error_count=fatal_count,
        warning_count=warn_count,
        stdout=stdout,
        stderr=stderr,
        command_args=cmd_args,
        started_at_utc=started_utc,
        ended_at_utc=ended_utc,
        inp_preview=inp_preview,
        dem_metadata=dem_metas,
        verification_report_path=ver_report_path,
        issues=issues,
        log_path=log_path,
    )
