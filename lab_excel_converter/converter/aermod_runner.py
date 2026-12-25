"""AERMOD executable discovery, runstream staging, subprocess execution, and output validation."""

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

from converter.config_loader import PipelineConfig

logger = logging.getLogger(__name__)

_VERSION_RE = re.compile(r"AERMOD\s*-?\s*VERSION\s+(\d{5})", re.IGNORECASE)
_SUCCESS_RE = re.compile(r"\*\*\*\s*AERMOD\s+Finishes\s+Successfully\s*\*\*\*", re.IGNORECASE)
_FATAL_COUNT_RE = re.compile(r"A\s+Total\s+of\s+(\d+)\s+Fatal\s+Error\s+Message", re.IGNORECASE)
_WARN_COUNT_RE = re.compile(r"A\s+Total\s+of\s+(\d+)\s+Warning\s+Message", re.IGNORECASE)


@dataclass
class AermodRunConfig:
    """Source, receptor, pollutant, and meteorological configuration for an AERMOD run."""

    sources: list[dict[str, Any]] = field(default_factory=list)
    receptors: list[tuple[float, float]] = field(default_factory=list)
    aermap_rou_path: Path | None = None
    aermap_sou_path: Path | None = None
    sfc_path: Path | None = None
    pfl_path: Path | None = None
    pollutant_id: str = "OTHER"
    averaging_periods: list[str] = field(default_factory=lambda: ["1", "24"])
    model_options: list[str] = field(default_factory=lambda: ["DFAULT", "CONC"])
    surf_station_id: str = "99999"
    surf_year: int = 2026
    ua_station_id: str = "99999"
    ua_year: int = 2026
    prof_base_elev_m: float = 0.0
    title: str = "Lab SMSLA AERMOD Dispersion Run"


@dataclass
class AermodExecutionResult:
    """Detailed outcome of an AERMOD executable run."""

    executable_path: Path | None
    executable_found: bool
    version: str | None
    status: str  # "SUCCESS", "FAILED", "INSUFFICIENT_DATA", "SKIPPED", "BLOCKED"
    exit_code: int | None = None
    execution_time_sec: float = 0.0
    work_dir: Path | None = None
    inp_path: Path | None = None
    out_path: Path | None = None
    sum_path: Path | None = None
    err_path: Path | None = None
    plot_files: list[Path] = field(default_factory=list)
    output_valid: bool = False
    fatal_error_count: int = 0
    warning_count: int = 0
    stdout: str = ""
    stderr: str = ""
    command_args: list[str] = field(default_factory=list)
    started_at_utc: str = ""
    ended_at_utc: str = ""
    inp_preview: str = ""
    concentration_summary: dict[str, Any] = field(default_factory=dict)
    missing_requirements: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    log_path: Path | None = None


def discover_aermod_executable(config: PipelineConfig) -> Path | None:
    """Locate aermod.exe from configuration or standard AERMOD/executable directory."""
    candidates = [
        config.aermod_exe,
        config.workspace_root / "AERMOD" / "executable" / "aermod.exe",
        config.workspace_root / "AERMOD" / "AERMOD.exe",
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def inspect_aermod_resources(config: PipelineConfig) -> dict[str, Any]:
    """Inspect available AERMOD user guide, sample instructions, and test cases."""
    user_guides = (
        sorted(p.name for p in config.aermod_user_guide_dir.iterdir() if p.is_file())
        if config.aermod_user_guide_dir.exists()
        else []
    )
    sample_instructions = (
        sorted(p.name for p in config.aermod_sample_instructions_dir.iterdir() if p.is_file())
        if config.aermod_sample_instructions_dir.exists()
        else []
    )
    test_cases = (
        sorted(p.name for p in config.aermod_test_cases_dir.iterdir())
        if config.aermod_test_cases_dir.exists()
        else []
    )
    return {
        "user_guide_dir": str(config.aermod_user_guide_dir),
        "user_guides": user_guides,
        "sample_run_instructions_dir": str(config.aermod_sample_instructions_dir),
        "sample_instructions": sample_instructions,
        "test_cases_dir": str(config.aermod_test_cases_dir),
        "test_cases": test_cases,
    }


def detect_aermod_version(config: PipelineConfig) -> str | None:
    """Detect installed AERMOD version from existing outputs or binary markers."""
    if config.aermod_working_dir.exists():
        for out_file in config.aermod_working_dir.rglob("*.out"):
            try:
                m = _VERSION_RE.search(out_file.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    return m.group(1)
            except OSError:
                continue

    exe = discover_aermod_executable(config)
    if exe is None:
        return None

    try:
        raw = exe.read_bytes()
        for pat in (rb"AERMOD\s*-?\s*VERSION\s+(\d{5})", rb"\b(26135|24142|23132)\b"):
            m = re.search(pat, raw)
            if m:
                return m.group(1).decode("ascii", errors="ignore")
    except OSError:
        pass
    return None


def build_aermod_runstream(
    stem: str,
    run_cfg: AermodRunConfig,
    sfc_name: str | None = None,
    pfl_name: str | None = None,
    rou_name: str | None = None,
    sou_name: str | None = None,
) -> str:
    """Render an AERMOD control runstream (aermod.inp) without executing."""
    model_opts = " ".join(run_cfg.model_options) if run_cfg.model_options else "DFAULT CONC"
    avertimes = " ".join(run_cfg.averaging_periods) if run_cfg.averaging_periods else "1 24 ANNUAL"

    lines = [
        "CO STARTING",
        f"   TITLEONE  {run_cfg.title[:68]}",
        f"   MODELOPT  {model_opts}",
        f"   AVERTIME  {avertimes}",
        f"   POLLUTID  {run_cfg.pollutant_id}",
        "   ERRORFIL  ERRORS.OUT",
        "   RUNORNOT  RUN",
        "CO FINISHED",
        "",
        "SO STARTING",
    ]

    if sou_name:
        lines.append(f"   INCLUDED  {sou_name}")
    elif run_cfg.aermap_sou_path and run_cfg.aermap_sou_path.exists():
        lines.append(f'   INCLUDED  "{run_cfg.aermap_sou_path}"')
    else:
        for idx, src in enumerate(run_cfg.sources, start=1):
            sid = str(src.get("id", f"STK{idx}"))[:12]
            stype = str(src.get("type", "POINT")).upper()
            sx = float(src.get("x", 0.0))
            sy = float(src.get("y", 0.0))
            sz = float(src.get("z", 0.0))
            lines.append(f"   LOCATION  {sid} {stype} {sx:.3f} {sy:.3f} {sz:.3f}")
            rate = float(src.get("emission_rate", 1.0))
            h = float(src.get("stack_height", 10.0))
            tk = float(src.get("stack_temp_k", 373.15))
            vel = float(src.get("exit_vel", 10.0))
            diam = float(src.get("stack_diam", 1.0))
            lines.append(f"   SRCPARAM  {sid} {rate:.6g} {h:.3f} {tk:.2f} {vel:.3f} {diam:.3f}")

    lines.extend([
        "   SRCGROUP  ALL",
        "SO FINISHED",
        "",
        "RE STARTING",
    ])

    if rou_name:
        lines.append(f"   INCLUDED  {rou_name}")
    elif run_cfg.aermap_rou_path and run_cfg.aermap_rou_path.exists():
        lines.append(f'   INCLUDED  "{run_cfg.aermap_rou_path}"')
    else:
        for rx, ry in run_cfg.receptors:
            lines.append(f"   DISCCART  {rx:.3f} {ry:.3f}")

    sfc_ref = sfc_name or str(run_cfg.sfc_path)
    lines.extend([
        "RE FINISHED",
        "",
        "ME STARTING",
        f"   SURFFILE  {sfc_ref}",
    ])
    if pfl_name:
        lines.append(f"   PROFFILE  {pfl_name}")
    elif run_cfg.pfl_path and run_cfg.pfl_path.exists():
        lines.append(f'   PROFFILE  "{run_cfg.pfl_path}"')
    lines.extend([
        f"   SURFDATA  {run_cfg.surf_station_id} {run_cfg.surf_year}",
        f"   UAIRDATA  {run_cfg.ua_station_id} {run_cfg.ua_year}",
        f"   PROFBASE  {run_cfg.prof_base_elev_m:.2f} METERS",
        "ME FINISHED",
        "",
        "OU STARTING",
        "   RECTABLE  ALLAVE FIRST",
        "   MAXTABLE  ALLAVE 50",
        "   SUMMFILE  aermod.sum",
        "   PLOTFILE  1 ALL FIRST aermod_01h.plt",
        "OU FINISHED",
    ])
    return "\n".join(lines) + "\n"


def stage_aermod_inputs(
    stem: str,
    run_cfg: AermodRunConfig,
    config: PipelineConfig,
) -> Path:
    """Build a valid AERMOD control file (aermod.inp) in AERMOD/working/<stem>/."""
    work_dir = config.aermod_working_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)

    sfc_name: str | None = None
    if run_cfg.sfc_path and run_cfg.sfc_path.exists():
        sfc_name = "met_surface.sfc"
        shutil.copy2(run_cfg.sfc_path, work_dir / sfc_name)

    pfl_name: str | None = None
    if run_cfg.pfl_path and run_cfg.pfl_path.exists():
        pfl_name = "met_profile.pfl"
        shutil.copy2(run_cfg.pfl_path, work_dir / pfl_name)

    rou_name: str | None = None
    if run_cfg.aermap_rou_path and run_cfg.aermap_rou_path.exists():
        rou_name = "receptors.rou"
        shutil.copy2(run_cfg.aermap_rou_path, work_dir / rou_name)

    sou_name: str | None = None
    if run_cfg.aermap_sou_path and run_cfg.aermap_sou_path.exists():
        sou_name = "sources.sou"
        shutil.copy2(run_cfg.aermap_sou_path, work_dir / sou_name)

    inp_path = work_dir / "aermod.inp"
    inp_path.write_text(
        build_aermod_runstream(
            stem,
            run_cfg,
            sfc_name=sfc_name,
            pfl_name=pfl_name,
            rou_name=rou_name,
            sou_name=sou_name,
        ),
        encoding="utf-8",
    )
    return inp_path


def extract_concentration_summary(plot_files: list[Path]) -> dict[str, Any]:
    """Extract peak concentration and receptor statistics from AERMOD .plt files."""
    if not plot_files:
        return {"record_count": 0, "max_concentration": None, "max_receptor": None}
    records: list[tuple[float, float, float]] = []
    for pf in plot_files:
        if not pf.exists():
            continue
        for raw in pf.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = raw.strip()
            if not ln or ln.startswith("*"):
                continue
            parts = ln.split()
            if len(parts) >= 3:
                try:
                    records.append((float(parts[0]), float(parts[1]), float(parts[2])))
                except ValueError:
                    continue
    if not records:
        return {"record_count": 0, "max_concentration": None, "max_receptor": None}
    peak = max(records, key=lambda r: r[2])
    return {
        "record_count": len(records),
        "max_concentration": peak[2],
        "max_receptor": {"x": peak[0], "y": peak[1]},
    }


def validate_aermod_output(out_path: Path) -> tuple[bool, int, int, list[str]]:
    """Validate AERMOD main output file (aermod.out) for completion and fatal errors."""
    issues: list[str] = []
    if not out_path.exists() or out_path.stat().st_size == 0:
        return False, 0, 0, [f"AERMOD output file missing or empty: {out_path}"]

    text = out_path.read_text(encoding="utf-8", errors="ignore")
    fatal_m = _FATAL_COUNT_RE.search(text)
    warn_m = _WARN_COUNT_RE.search(text)
    fatal_count = int(fatal_m.group(1)) if fatal_m else 0
    warn_count = int(warn_m.group(1)) if warn_m else 0

    if not _SUCCESS_RE.search(text):
        issues.append("AERMOD did not report 'AERMOD Finishes Successfully'.")
    if fatal_count > 0:
        issues.append(f"AERMOD reported {fatal_count} fatal error(s).")

    return len(issues) == 0, fatal_count, warn_count, issues


def run_aermod(
    stem: str,
    config: PipelineConfig,
    run_cfg: AermodRunConfig | None = None,
) -> AermodExecutionResult:
    """
    Validate inputs, stage aermod.inp, execute aermod.exe, and validate dispersion outputs.
    Never invents missing source, receptor, or meteorological inputs.
    """
    exe = discover_aermod_executable(config)
    version = detect_aermod_version(config)

    if exe is None:
        return AermodExecutionResult(
            executable_path=None,
            executable_found=False,
            version=version,
            status="BLOCKED",
            missing_requirements=["aermod.exe not found in AERMOD/executable/"],
        )

    if run_cfg is None:
        return AermodExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="SKIPPED",
            missing_requirements=[
                "AERMOD run configuration (emission sources, receptors/AERMAP terrain, and SFC meteorology) not provided."
            ],
        )

    missing_reqs: list[str] = []
    if run_cfg.sfc_path is None or not run_cfg.sfc_path.exists():
        missing_reqs.append("Valid EPA AERMET .SFC surface meteorological file is required for AERMOD.")
    if run_cfg.pfl_path is None or not run_cfg.pfl_path.exists():
        missing_reqs.append("Valid EPA AERMET .PFL profile meteorological file (PROFFILE) is required for AERMOD.")
    if not run_cfg.sources and (run_cfg.aermap_sou_path is None or not run_cfg.aermap_sou_path.exists()):
        missing_reqs.append("At least one emission source (SO pathway) is required for AERMOD.")
    if not run_cfg.receptors and (run_cfg.aermap_rou_path is None or not run_cfg.aermap_rou_path.exists()):
        missing_reqs.append("Receptor coordinates or validated AERMAP .rou output required for AERMOD.")

    if missing_reqs:
        return AermodExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="INSUFFICIENT_DATA",
            missing_requirements=missing_reqs,
        )

    inp_path = stage_aermod_inputs(stem=stem, run_cfg=run_cfg, config=config)
    inp_preview = inp_path.read_text(encoding="utf-8", errors="ignore")
    work_dir = inp_path.parent
    out_path = work_dir / "aermod.out"
    sum_path = work_dir / "aermod.sum"
    err_path = work_dir / "ERRORS.OUT"
    cmd_args = [str(exe)]
    started_utc = datetime.now(timezone.utc).isoformat()

    start_t = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd_args,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=config.aermod_timeout,
            check=False,
        )
        elapsed = time.perf_counter() - start_t
        ended_utc = datetime.now(timezone.utc).isoformat()
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        exit_code = proc.returncode
    except OSError as exc:
        elapsed = time.perf_counter() - start_t
        ended_utc = datetime.now(timezone.utc).isoformat()
        err_msg = f"OS blocked or failed to launch aermod.exe: {exc}"
        return AermodExecutionResult(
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
            issues=[err_msg],
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - start_t
        return AermodExecutionResult(
            executable_path=exe,
            executable_found=True,
            version=version,
            status="FAILED",
            execution_time_sec=elapsed,
            work_dir=work_dir,
            inp_path=inp_path,
            stderr=f"AERMOD timed out after {config.aermod_timeout}s: {exc}",
            issues=["AERMOD execution timed out."],
        )

    out_valid, fatal_cnt, warn_cnt, issues = validate_aermod_output(out_path)
    seen_plots: dict[Path, Path] = {}
    for p in list(work_dir.glob("*.plt")) + list(work_dir.glob("*.PLT")):
        seen_plots[p.resolve()] = p
    plot_files = sorted(seen_plots.values())
    conc_summary = extract_concentration_summary(plot_files)
    status = "SUCCESS" if (exit_code == 0 and out_valid) else "FAILED"

    config.aermod_logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = config.aermod_logs_dir / f"{stem}_aermod.log"
    log_path.write_text(
        f"AERMOD Version: {version or 'unknown'}\n"
        f"Executable: {exe}\n"
        f"Working Dir: {work_dir}\n"
        f"Exit Code: {exit_code}\n"
        f"Elapsed Sec: {elapsed:.3f}\n"
        f"Status: {status}\n"
        f"Fatal Errors: {fatal_cnt}\n"
        f"Warnings: {warn_cnt}\n"
        f"Issues: {issues}\n\n"
        f"--- STDOUT ---\n{stdout}\n\n"
        f"--- STDERR ---\n{stderr}\n",
        encoding="utf-8",
    )

    return AermodExecutionResult(
        executable_path=exe,
        executable_found=True,
        version=version,
        status=status,
        exit_code=exit_code,
        execution_time_sec=elapsed,
        work_dir=work_dir,
        inp_path=inp_path,
        out_path=out_path if out_path.exists() else None,
        sum_path=sum_path if sum_path.exists() else None,
        err_path=err_path if err_path.exists() else None,
        plot_files=plot_files,
        output_valid=out_valid,
        fatal_error_count=fatal_cnt,
        warning_count=warn_cnt,
        stdout=stdout,
        stderr=stderr,
        command_args=cmd_args,
        started_at_utc=started_utc,
        ended_at_utc=ended_utc,
        inp_preview=inp_preview,
        concentration_summary=conc_summary,
        issues=issues,
        log_path=log_path,
    )
