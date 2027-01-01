"""AERMET executable discovery, control-file staging, subprocess execution, and output validation."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from converter.config_loader import PipelineConfig
from converter.sfc_generator import (
    _convert_pressure_to_mb,
    _convert_wind_speed_to_mps,
    _to_wind_direction,
)
from converter.validator import parse_timestamps

logger = logging.getLogger(__name__)

_VERSION_RE = re.compile(r"AERMET\s+VERSION\s+(\d{5})", re.IGNORECASE)
_UNSUCCESSFUL_RE = re.compile(r"UN-?SUCCESSFUL", re.IGNORECASE)
_SUCCESSFUL_RE = re.compile(r"AERMET\s+FINISHED\s+SUCCESSFULLY", re.IGNORECASE)
_MSG_CODE_RE = re.compile(r"^\s*([A-Z]+)\s+([EWI]\d{2,3})\s+(\S+)\s+(.*)$")


@dataclass
class AermetExecutionResult:
    """Detailed outcome of an AERMET executable run."""

    executable_path: Path | None
    executable_found: bool
    version: str | None
    status: str  # "SUCCESS", "FAILED", "INSUFFICIENT_DATA", "SKIPPED", "BLOCKED"
    exit_code: int | None = None
    execution_time_sec: float = 0.0
    work_dir: Path | None = None
    inp_path: Path | None = None
    onsite_path: Path | None = None
    report_path: Path | None = None
    message_path: Path | None = None
    sfc_path: Path | None = None
    pfl_path: Path | None = None
    sfc_valid: bool = False
    pfl_valid: bool = False
    stdout: str = ""
    stderr: str = ""
    command_args: list[str] = field(default_factory=list)
    started_at_utc: str = ""
    ended_at_utc: str = ""
    inp_preview: str = ""
    fatal_messages: list[str] = field(default_factory=list)
    warning_messages: list[str] = field(default_factory=list)
    missing_requirements: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    log_path: Path | None = None


def discover_aermet_executable(config: PipelineConfig) -> Path | None:
    """Locate aermet.exe from configuration or standard AERMET/executable directory."""
    candidates = [
        config.aermet_exe,
        config.workspace_root / "AERMET" / "executable" / "aermet.exe",
        config.workspace_root / "AERMET" / "AERMET.exe",
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def inspect_aermet_resources(config: PipelineConfig) -> dict[str, Any]:
    """Inspect available AERMET user guide and test cases."""
    user_guides = (
        sorted(p.name for p in config.aermet_user_guide_dir.iterdir() if p.is_file())
        if config.aermet_user_guide_dir.exists()
        else []
    )
    test_cases = (
        sorted(p.name for p in config.aermet_test_cases_dir.iterdir())
        if config.aermet_test_cases_dir.exists()
        else []
    )
    return {
        "user_guide_dir": str(config.aermet_user_guide_dir),
        "user_guides": user_guides,
        "test_cases_dir": str(config.aermet_test_cases_dir),
        "test_cases": test_cases,
    }


def detect_aermet_version(config: PipelineConfig) -> str | None:
    """Detect installed AERMET version from existing working reports or a quick probe."""
    if config.aermet_working_dir.exists():
        for rpt in config.aermet_working_dir.rglob("*report*.txt"):
            try:
                text = rpt.read_text(encoding="utf-8", errors="ignore")
                match = _VERSION_RE.search(text)
                if match:
                    return match.group(1)
            except OSError:
                continue

    exe = discover_aermet_executable(config)
    if exe is None:
        return None

    # Probe binary strings for "VERSION  XXXXX" or "26135" style marker without modifying working files
    try:
        raw = exe.read_bytes()
        for pat in (rb"AERMET\s+VERSION\s+(\d{5})", rb"VERSION\s+(\d{5})"):
            m = re.search(pat, raw)
            if m:
                return m.group(1).decode("ascii", errors="ignore")
    except OSError:
        pass
    return None


def _aggregate_hourly_onsite(
    df: pd.DataFrame,
    units: dict[str, str],
) -> pd.DataFrame:
    """Aggregate sub-hourly weather observations into hourly records for AERMET ONSITE."""
    work = df.copy()
    work["_ts"] = parse_timestamps(work)
    work = work.dropna(subset=["_ts"]).copy()
    if work.empty:
        return work

    work["_hour_bucket"] = work["_ts"].dt.floor("h")

    agg_rows: list[dict[str, Any]] = []
    for hour_ts, grp in work.groupby("_hour_bucket", sort=True):
        row_out: dict[str, Any] = {"timestamp": hour_ts}

        if "temperature" in grp.columns:
            temps = pd.to_numeric(grp["temperature"], errors="coerce").dropna()
            if not temps.empty:
                u = (units.get("temperature") or "c").strip().lower()
                mean_t = float(temps.mean())
                if u in {"k", "kelvin"}:
                    mean_t -= 273.15
                elif u in {"f", "°f", "fahrenheit"}:
                    mean_t = (mean_t - 32.0) * 5.0 / 9.0
                row_out["temperature"] = round(mean_t, 2)

        if "wind_speed" in grp.columns:
            ws_vals = [
                _convert_wind_speed_to_mps(float(v), units.get("wind_speed"))
                for v in pd.to_numeric(grp["wind_speed"], errors="coerce").dropna()
            ]
            if ws_vals:
                row_out["wind_speed"] = round(sum(ws_vals) / len(ws_vals), 2)

        if "wind_direction" in grp.columns:
            wd_vals = [
                w for w in (_to_wind_direction(v) for v in grp["wind_direction"]) if w is not None
            ]
            if wd_vals:
                row_out["wind_direction"] = round(sum(wd_vals) / len(wd_vals), 1)

        if "humidity" in grp.columns:
            rh_vals = pd.to_numeric(grp["humidity"], errors="coerce").dropna()
            if not rh_vals.empty:
                row_out["humidity"] = round(float(rh_vals.mean()), 1)

        if "pressure" in grp.columns:
            pr_vals = [
                _convert_pressure_to_mb(float(v), units.get("pressure"))
                for v in pd.to_numeric(grp["pressure"], errors="coerce").dropna()
            ]
            if pr_vals:
                row_out["pressure"] = round(sum(pr_vals) / len(pr_vals), 1)

        if "solar_radiation" in grp.columns:
            sr_vals = pd.to_numeric(grp["solar_radiation"], errors="coerce").dropna()
            if not sr_vals.empty:
                row_out["solar_radiation"] = round(float(sr_vals.mean()), 1)

        agg_rows.append(row_out)

    return pd.DataFrame(agg_rows)


def stage_aermet_inputs(
    df: pd.DataFrame,
    stem: str,
    config: PipelineConfig,
    units: dict[str, str] | None = None,
    station_meta: dict[str, Any] | None = None,
    upperair_file: Path | None = None,
    surface_file: Path | None = None,
) -> tuple[Path, Path, list[str]]:
    """
    Stage AERMET ONSITE data and combined Stage 1+2 control file (aermet.inp).
    Returns (inp_path, onsite_path, missing_requirements).
    """
    units = units or {}
    station = {**config.raw["aermet"].get("default_station", {}), **(station_meta or {})}

    work_dir = config.aermet_working_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)

    hourly_df = _aggregate_hourly_onsite(df, units=units)
    if hourly_df.empty:
        raise ValueError("No valid timestamps available to stage AERMET ONSITE input.")

    missing_reqs: list[str] = []
    has_ws = "wind_speed" in hourly_df.columns and hourly_df["wind_speed"].notna().any()
    has_wd = "wind_direction" in hourly_df.columns and hourly_df["wind_direction"].notna().any()
    has_tt = "temperature" in hourly_df.columns and hourly_df["temperature"].notna().any()

    if not has_ws or not has_wd:
        missing_reqs.append("Both wind_speed and wind_direction are required together for AERMET ONSITE (E60).")
    if not has_tt:
        missing_reqs.append("Temperature (TT01) is required for AERMET ONSITE.")
    if upperair_file is None:
        missing_reqs.append(
            "Upper-air sounding data (UPPERAIR pathway) is not provided; AERMET METPREP requires upper-air soundings to compute boundary-layer/PFL parameters."
        )

    start_date = hourly_df["timestamp"].min().strftime("%Y/%m/%d")
    end_date = hourly_df["timestamp"].max().strftime("%Y/%m/%d")

    has_srad = "solar_radiation" in hourly_df.columns and hourly_df["solar_radiation"].notna().any()

    onsite_path = work_dir / f"{stem}_onsite.met"
    read_vars = ["OSDY", "OSMO", "OSYR", "OSHR"]
    if has_tt:
        read_vars.append("TT01")
    if has_ws:
        read_vars.append("WS01")
    if has_wd:
        read_vars.append("WD01")
    if "humidity" in hourly_df.columns:
        read_vars.append("RH01")
    if "pressure" in hourly_df.columns:
        read_vars.append("PRES")
    if has_srad:
        read_vars.append("INSO")

    onsite_lines: list[str] = []
    for _, row in hourly_df.iterrows():
        ts = row["timestamp"]
        fields = [
            f"{ts.day:2d}",
            f"{ts.month:2d}",
            f"{ts.year % 100:2d}",
            f"{ts.hour + 1:2d}",
        ]
        if has_tt:
            val = row.get("temperature")
            fields.append(f"{(-99.0 if pd.isna(val) else float(val)):7.2f}")
        if has_ws:
            val = row.get("wind_speed")
            fields.append(f"{(-999.0 if pd.isna(val) else float(val)):7.2f}")
        if has_wd:
            val = row.get("wind_direction")
            fields.append(f"{(-999.0 if pd.isna(val) else float(val)):7.1f}")
        if "humidity" in hourly_df.columns:
            val = row.get("humidity")
            fields.append(f"{(-999.0 if pd.isna(val) else float(val)):7.1f}")
        if "pressure" in hourly_df.columns:
            val = row.get("pressure")
            # AERMET ONSITE PRES default unit is tenths of millibars (0.1 mb)
            pres_tenths = -9999.0 if pd.isna(val) else float(val) * 10.0
            fields.append(f"{pres_tenths:8.1f}")
        if has_srad:
            val = row.get("solar_radiation")
            fields.append(f"{(-999.0 if pd.isna(val) else float(val)):7.1f}")
        onsite_lines.append(" ".join(fields))

    onsite_path.write_text("\n".join(onsite_lines) + "\n", encoding="utf-8")

    inp_lines = [
        "JOB",
        f"   REPORT    {stem}_report.txt",
        f"   MESSAGES  {stem}_message.txt",
    ]
    if upperair_file is not None and upperair_file.exists():
        from converter.igra_parser import parse_igra_file
        igra_meta = parse_igra_file(upperair_file)
        ua_id = "".join(ch for ch in igra_meta.station_id if ch.isdigit())[-5:] or "43346"
        ua_elev = float(station.get("elevation_m", 0.0))
        ua_local_name = upperair_file.name.replace(" ", "_")
        shutil.copy2(upperair_file, work_dir / ua_local_name)
        inp_lines.extend([
            "UPPERAIR",
            f"   DATA      {ua_local_name} IGRA",
            f"   XDATES    {start_date} TO {end_date}",
            f"   LOCATION  {ua_id} {igra_meta.latitude} {igra_meta.longitude} 0 {ua_elev:.1f}",
        ])
    if surface_file is not None and surface_file.exists():
        sf_local_name = surface_file.name.replace(" ", "_")
        shutil.copy2(surface_file, work_dir / sf_local_name)
        inp_lines.extend([
            "SURFACE",
            f"   DATA      {sf_local_name}",
            f"   XDATES    {start_date} TO {end_date}",
        ])

    inp_lines.extend([
        "ONSITE",
        f"   DATA      {onsite_path.name}",
        f"   XDATES    {start_date} TO {end_date}",
        f"   LOCATION  {station['site_id']} {station['latitude']} {station['longitude']} {station['time_adjust']}",
        f"   READ      1 {' '.join(read_vars)}",
        "   FORMAT    1 FREE",
        f"   OSHEIGHTS {float(station['anemometer_height_m']):.1f}",
        f"   THRESHOLD {float(station['threshold_ws_mps']):.2f}",
        "METPREP",
        f"   OUTPUT    {stem}_aermet.sfc",
        f"   PROFILE   {stem}_aermet.pfl",
        f"   XDATES    {start_date} TO {end_date}",
        "   FREQ_SECT ANNUAL 1",
        "   SECTOR    1 0 360",
        f"   SITE_CHAR 1 1 {station['albedo']} {station['bowen_ratio']} {station['surface_roughness_m']}",
        "",
    ])

    inp_path = work_dir / "aermet.inp"
    inp_path.write_text("\n".join(inp_lines), encoding="utf-8")
    return inp_path, onsite_path, missing_reqs


def _validate_aermet_sfc_file(sfc_path: Path) -> bool:
    if not sfc_path.exists() or sfc_path.stat().st_size == 0:
        return False
    lines = [ln for ln in sfc_path.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    if len(lines) < 2:
        return False
    return len(lines[1].split()) >= 25


def _validate_aermet_pfl_file(pfl_path: Path) -> bool:
    if not pfl_path.exists() or pfl_path.stat().st_size == 0:
        return False
    lines = [ln for ln in pfl_path.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    if not lines:
        return False
    return len(lines[0].split()) >= 11


def _parse_aermet_messages(message_path: Path) -> tuple[list[str], list[str]]:
    fatal: list[str] = []
    warnings: list[str] = []
    if not message_path.exists():
        return fatal, warnings
    for line in message_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = _MSG_CODE_RE.match(line)
        if not m:
            continue
        code = m.group(2)
        if code.startswith("E"):
            fatal.append(line.strip())
        elif code.startswith("W"):
            warnings.append(line.strip())
    return fatal, warnings


def run_aermet(
    df: pd.DataFrame,
    stem: str,
    config: PipelineConfig,
    units: dict[str, str] | None = None,
    station_meta: dict[str, Any] | None = None,
    upperair_file: Path | None = None,
    surface_file: Path | None = None,
) -> AermetExecutionResult:
    """
    Stage inputs, execute aermet.exe via subprocess, capture logs/reports,
    and validate generated SFC/PFL outputs.
    """
    exe = discover_aermet_executable(config)
    version = detect_aermet_version(config)
    if exe is None:
        return AermetExecutionResult(
            executable_path=None,
            executable_found=False,
            version=version,
            status="SKIPPED",
            missing_requirements=["aermet.exe not found in AERMET/executable/"],
        )

    inp_path, onsite_path, missing_reqs = stage_aermet_inputs(
        df=df,
        stem=stem,
        config=config,
        units=units,
        station_meta=station_meta,
        upperair_file=upperair_file,
        surface_file=surface_file,
    )
    work_dir = inp_path.parent
    inp_preview = inp_path.read_text(encoding="utf-8", errors="ignore")
    report_path = work_dir / f"{stem}_report.txt"
    message_path = work_dir / f"{stem}_message.txt"
    sfc_path = work_dir / f"{stem}_aermet.sfc"
    pfl_path = work_dir / f"{stem}_aermet.pfl"
    cmd_args = [str(exe), inp_path.name]
    started_utc = datetime.now(timezone.utc).isoformat()

    start_t = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd_args,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=config.aermet_timeout,
        )
        elapsed = round(time.perf_counter() - start_t, 3)
        ended_utc = datetime.now(timezone.utc).isoformat()
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        exit_code = proc.returncode
    except OSError as exc:
        elapsed = round(time.perf_counter() - start_t, 3)
        ended_utc = datetime.now(timezone.utc).isoformat()
        err_msg = f"OS blocked or failed to launch aermet.exe: {exc}"
        config.aermet_logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = config.aermet_logs_dir / f"{stem}_aermet_run.log"
        log_path.write_text(
            f"AERMET Execution Log: {stem}\n"
            f"Executable : {exe}\n"
            f"Version    : {version or 'unknown'}\n"
            f"Status     : BLOCKED\n"
            f"Command    : {cmd_args}\n"
            f"Started    : {started_utc}\n"
            f"Ended      : {ended_utc}\n"
            f"Error      : {err_msg}\n",
            encoding="utf-8",
        )
        return AermetExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="BLOCKED",
            execution_time_sec=elapsed,
            work_dir=work_dir,
            inp_path=inp_path,
            onsite_path=onsite_path,
            stderr=str(exc),
            command_args=cmd_args,
            started_at_utc=started_utc,
            ended_at_utc=ended_utc,
            inp_preview=inp_preview,
            missing_requirements=missing_reqs,
            issues=[err_msg],
            log_path=log_path,
        )
    except subprocess.TimeoutExpired:
        elapsed = round(time.perf_counter() - start_t, 3)
        ended_utc = datetime.now(timezone.utc).isoformat()
        return AermetExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="FAILED",
            execution_time_sec=elapsed,
            work_dir=work_dir,
            inp_path=inp_path,
            onsite_path=onsite_path,
            stderr=f"AERMET timed out after {config.aermet_timeout}s",
            command_args=cmd_args,
            started_at_utc=started_utc,
            ended_at_utc=ended_utc,
            inp_preview=inp_preview,
            missing_requirements=missing_reqs,
            issues=[f"AERMET timed out after {config.aermet_timeout}s"],
        )

    # Parse version, messages, and output validity (never rely on exit code alone)
    if report_path.exists():
        rpt_text = report_path.read_text(encoding="utf-8", errors="ignore")
        m_ver = _VERSION_RE.search(rpt_text)
        if m_ver:
            version = m_ver.group(1)

    fatal_msgs, warn_msgs = _parse_aermet_messages(message_path)
    sfc_valid = _validate_aermet_sfc_file(sfc_path)
    pfl_valid = _validate_aermet_pfl_file(pfl_path)

    unsuccessful_marker = bool(_UNSUCCESSFUL_RE.search(stdout)) or (
        report_path.exists()
        and bool(_UNSUCCESSFUL_RE.search(report_path.read_text(encoding="utf-8", errors="ignore")))
    )
    successful_marker = bool(_SUCCESSFUL_RE.search(stdout))

    if exit_code == 0 and successful_marker and not unsuccessful_marker and not fatal_msgs and sfc_valid:
        status = "SUCCESS"
    elif missing_reqs and (fatal_msgs or unsuccessful_marker):
        status = "INSUFFICIENT_DATA"
    else:
        status = "FAILED"

    config.aermet_logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = config.aermet_logs_dir / f"{stem}_aermet_run.log"
    log_lines = [
        f"AERMET Execution Log: {stem}",
        f"Executable : {exe}",
        f"Version    : {version or 'unknown'}",
        f"Status     : {status}",
        f"Exit Code  : {exit_code}",
        f"Duration   : {elapsed:.3f}s",
        f"Work Dir   : {work_dir}",
        f"SFC Valid  : {sfc_valid} ({sfc_path})",
        f"PFL Valid  : {pfl_valid} ({pfl_path})",
        f"Missing Req: {missing_reqs}",
        f"Fatal Msgs : {fatal_msgs}",
        f"Warnings   : {warn_msgs}",
        "--- STDOUT ---",
        stdout.strip(),
        "--- STDERR ---",
        stderr.strip(),
    ]
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    return AermetExecutionResult(
        executable_path=exe,
        executable_found=True,
        version=version,
        status=status,
        exit_code=exit_code,
        execution_time_sec=elapsed,
        work_dir=work_dir,
        inp_path=inp_path,
        onsite_path=onsite_path,
        report_path=report_path if report_path.exists() else None,
        message_path=message_path if message_path.exists() else None,
        sfc_path=sfc_path if sfc_path.exists() else None,
        pfl_path=pfl_path if pfl_path.exists() else None,
        sfc_valid=sfc_valid,
        pfl_valid=pfl_valid,
        stdout=stdout,
        stderr=stderr,
        command_args=cmd_args,
        started_at_utc=started_utc,
        ended_at_utc=ended_utc,
        inp_preview=inp_preview,
        fatal_messages=fatal_msgs,
        warning_messages=warn_msgs,
        missing_requirements=missing_reqs,
        log_path=log_path,
    )
