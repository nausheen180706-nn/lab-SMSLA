"""AERMET integration, control-file staging, and SFC/PLC output analysis module."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from converter.sfc_generator import (
    _convert_pressure_to_mb,
    _convert_temp_to_kelvin,
    _convert_wind_speed_to_mps,
)
from converter.validator import parse_timestamps

logger = logging.getLogger(__name__)

# Official AERMET Table C-4 (SFC) and Table C-5 (PFL/PLC) expected field counts
SFC_MIN_FIELDS = 25
PLC_EXPECTED_FIELDS = 11


@dataclass
class AermetPaths:
    """Resolved paths to the workspace AERMET, verifier, and logs directories."""

    aermet_dir: Path
    executable: Path
    working_dir: Path
    test_cases_dir: Path
    user_guide_dir: Path
    logs_dir: Path
    verifier_actual_sfc: Path
    verifier_actual_pfl: Path
    verifier_reports_dir: Path

    @classmethod
    def from_project_root(cls, workspace_root: Path) -> "AermetPaths":
        aermet_dir = workspace_root / "AERMET"
        verifier_dir = workspace_root / "verifier"
        return cls(
            aermet_dir=aermet_dir,
            executable=aermet_dir / "executable" / "aermet.exe",
            working_dir=aermet_dir / "working",
            test_cases_dir=aermet_dir / "test_cases",
            user_guide_dir=aermet_dir / "user_guide",
            logs_dir=workspace_root / "logs",
            verifier_actual_sfc=verifier_dir / "actual_output" / "sfc",
            verifier_actual_pfl=verifier_dir / "actual_output" / "pfl",
            verifier_reports_dir=verifier_dir / "comparison_reports",
        )


@dataclass
class OutputAnalysisResult:
    """Results from analyzing generated .sfc and .plc files against input data & AERMET specs."""

    sfc_records: int = 0
    plc_records: int = 0
    sfc_format_valid: bool = True
    plc_format_valid: bool = True
    max_temp_diff_k: float = 0.0
    max_ws_diff_mps: float = 0.0
    max_press_diff_mb: float = 0.0
    missing_summary: dict[str, int] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    report_path: Path | None = None
    aermet_exe_status: str = "not_run"


def stage_aermet_working_files(
    df: pd.DataFrame,
    stem: str,
    paths: AermetPaths,
    units: dict[str, str] | None = None,
) -> Path:
    """
    Stage an AERMET ONSITE data file and combined Stage 1+2 control file (aermet.inp)
    inside AERMET/working/<stem>/ following AERMET 26135 syntax.
    """
    units = units or {}
    work_dir = paths.working_dir / stem
    work_dir.mkdir(parents=True, exist_ok=True)

    timestamps = parse_timestamps(df)
    valid_ts = timestamps.dropna()
    start_date = valid_ts.min().strftime("%Y/%m/%d") if not valid_ts.empty else "2026/01/01"
    end_date = valid_ts.max().strftime("%Y/%m/%d") if not valid_ts.empty else "2026/01/01"

    onsite_path = work_dir / f"{stem}_onsite.met"
    onsite_lines: list[str] = []
    for idx, row in df.iterrows():
        ts = timestamps.iloc[idx]
        if pd.isna(ts):
            continue
        ws = _convert_wind_speed_to_mps(
            pd.to_numeric(row.get("wind_speed"), errors="coerce") if pd.notna(row.get("wind_speed")) else None,
            units.get("wind_speed"),
        )
        ws_val = -999.0 if pd.isna(ws) else ws
        tt = pd.to_numeric(row.get("temperature"), errors="coerce")
        tt_val = -99.0 if pd.isna(tt) else float(tt)
        onsite_lines.append(
            f"{ts.day:2d} {ts.month:2d} {ts.year % 100:2d} {ts.hour + 1:2d} {tt_val:7.2f} {ws_val:7.2f}"
        )

    onsite_path.write_text("\n".join(onsite_lines) + "\n", encoding="utf-8")

    inp_path = work_dir / "aermet.inp"
    inp_content = "\n".join([
        "JOB",
        f"   REPORT    {stem}_report.txt",
        f"   MESSAGES  {stem}_message.txt",
        "ONSITE",
        f"   DATA      {onsite_path.name}",
        f"   XDATES    {start_date} TO {end_date}",
        "   LOCATION  99999 00.00N 000.00E 0",
        "   READ      1 OSDY OSMO OSYR OSHR TT01 WS01",
        "   FORMAT    1 FREE",
        "   OSHEIGHTS 10.0",
        "   THRESHOLD 0.5",
        "METPREP",
        f"   OUTPUT    {stem}_aermet.sfc",
        f"   PROFILE   {stem}_aermet.pfl",
        "   FREQ_SECT ANNUAL 1",
        "   SECTOR    1 0 360",
        "   SITE_CHAR 1 1 0.15 1.0 0.10",
        "",
    ])
    inp_path.write_text(inp_content, encoding="utf-8")
    return inp_path


def try_run_aermet_executable(inp_path: Path, paths: AermetPaths) -> str:
    """Attempt to execute AERMET/executable/aermet.exe on the staged control file."""
    if not paths.executable.exists():
        return f"skipped (aermet.exe not found at {paths.executable})"
    try:
        proc = subprocess.run(
            [str(paths.executable), str(inp_path)],
            cwd=str(inp_path.parent),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode == 0:
            return "success (exit code 0)"
        return f"failed (exit code {proc.returncode})"
    except OSError as exc:
        return f"blocked_by_os ({exc})"
    except subprocess.TimeoutExpired:
        return "timeout (exceeded 60s)"


def analyze_aermod_outputs(
    input_df: pd.DataFrame,
    stem: str,
    paths: AermetPaths,
    sfc_path: Path | None = None,
    plc_path: Path | None = None,
    units: dict[str, str] | None = None,
    run_aermet_exe: bool = False,
) -> OutputAnalysisResult:
    """
    Analyze generated .sfc and .plc files against the input meteorological DataFrame
    and official AERMET Table C-4 / C-5 specifications.
    """
    units = units or {}
    result = OutputAnalysisResult()
    timestamps = parse_timestamps(input_df)

    # Stage AERMET control files in AERMET/working/<stem>/
    inp_path = stage_aermet_working_files(input_df, stem, paths, units=units)
    if run_aermet_exe:
        result.aermet_exe_status = try_run_aermet_executable(inp_path, paths)
    else:
        result.aermet_exe_status = (
            f"staged at {inp_path.parent} (exe available={paths.executable.exists()})"
        )

    # Copy actual outputs into verifier/actual_output/ for side-by-side tracking
    if sfc_path and sfc_path.exists():
        paths.verifier_actual_sfc.mkdir(parents=True, exist_ok=True)
        (paths.verifier_actual_sfc / sfc_path.name).write_text(
            sfc_path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    if plc_path and plc_path.exists():
        paths.verifier_actual_pfl.mkdir(parents=True, exist_ok=True)
        (paths.verifier_actual_pfl / f"{stem}.pfl").write_text(
            plc_path.read_text(encoding="utf-8"), encoding="utf-8"
        )

    # 1. Analyze .sfc against Table C-4 & input measurements
    if sfc_path and sfc_path.exists():
        sfc_lines = [ln for ln in sfc_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if len(sfc_lines) < 2:
            result.sfc_format_valid = False
            result.issues.append("SFC file has no hourly data records after header.")
        else:
            data_lines = sfc_lines[1:]
            result.sfc_records = len(data_lines)
            if result.sfc_records != len(input_df):
                result.sfc_format_valid = False
                result.issues.append(
                    f"SFC record count ({result.sfc_records}) != input row count ({len(input_df)})."
                )

            missing_ws = missing_wd = missing_temp = missing_rh = missing_press = 0
            for i, line in enumerate(data_lines):
                parts = line.split()
                if len(parts) < SFC_MIN_FIELDS:
                    result.sfc_format_valid = False
                    result.issues.append(f"SFC line {i + 2}: expected >={SFC_MIN_FIELDS} fields, got {len(parts)}.")
                    continue

                sfc_ws = float(parts[15])
                sfc_wd = float(parts[16])
                sfc_temp_k = float(parts[18])
                sfc_rh = int(float(parts[22]))
                sfc_press = int(float(parts[23]))

                if sfc_ws >= 998.9:
                    missing_ws += 1
                elif i < len(input_df):
                    raw_ws = pd.to_numeric(input_df.iloc[i].get("wind_speed"), errors="coerce")
                    if pd.notna(raw_ws):
                        exp_ws = _convert_wind_speed_to_mps(float(raw_ws), units.get("wind_speed"))
                        result.max_ws_diff_mps = max(result.max_ws_diff_mps, abs(sfc_ws - exp_ws))

                if sfc_wd >= 998.9:
                    missing_wd += 1
                if sfc_temp_k >= 998.9:
                    missing_temp += 1
                elif i < len(input_df):
                    raw_t = pd.to_numeric(input_df.iloc[i].get("temperature"), errors="coerce")
                    if pd.notna(raw_t):
                        exp_k = _convert_temp_to_kelvin(float(raw_t), units.get("temperature"))
                        result.max_temp_diff_k = max(result.max_temp_diff_k, abs(sfc_temp_k - exp_k))

                if sfc_rh >= 999:
                    missing_rh += 1
                if sfc_press >= 9999:
                    missing_press += 1
                elif i < len(input_df):
                    raw_p = pd.to_numeric(input_df.iloc[i].get("pressure"), errors="coerce")
                    if pd.notna(raw_p):
                        exp_mb = _convert_pressure_to_mb(float(raw_p), units.get("pressure"))
                        result.max_press_diff_mb = max(result.max_press_diff_mb, abs(sfc_press - round(exp_mb)))

            result.missing_summary.update({
                "sfc_missing_ws": missing_ws,
                "sfc_missing_wd": missing_wd,
                "sfc_missing_temp": missing_temp,
                "sfc_missing_rh": missing_rh,
                "sfc_missing_press": missing_press,
            })

    # 2. Analyze .plc against Table C-5 & input timestamps
    if plc_path and plc_path.exists():
        plc_lines = [ln for ln in plc_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        result.plc_records = len(plc_lines)
        if result.plc_records != len(input_df):
            result.plc_format_valid = False
            result.issues.append(
                f"PLC record count ({result.plc_records}) != input row count ({len(input_df)})."
            )

        for i, line in enumerate(plc_lines):
            parts = line.split()
            if len(parts) != PLC_EXPECTED_FIELDS:
                result.plc_format_valid = False
                result.issues.append(f"PLC line {i + 1}: expected {PLC_EXPECTED_FIELDS} fields, got {len(parts)}.")
                continue
            if i < len(timestamps) and pd.notna(timestamps.iloc[i]):
                ts = timestamps.iloc[i]
                yr, mo, dy, hr = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
                if (yr, mo, dy, hr) != (ts.year % 100, ts.month, ts.day, ts.hour + 1):
                    result.plc_format_valid = False
                    result.issues.append(f"PLC line {i + 1}: timestamp mismatch with input row {i + 1}.")

    # Write analysis report to logs/ and verifier/comparison_reports/
    paths.logs_dir.mkdir(parents=True, exist_ok=True)
    paths.verifier_reports_dir.mkdir(parents=True, exist_ok=True)
    report_lines = [
        "=============================================================",
        f"AERMET OUTPUT ANALYSIS REPORT: {stem}",
        "=============================================================",
        f"AERMET Directory      : {paths.aermet_dir}",
        f"AERMET Executable     : {paths.executable} ({result.aermet_exe_status})",
        f"Input Rows            : {len(input_df)}",
        f"SFC Records           : {result.sfc_records} (valid={result.sfc_format_valid})",
        f"PLC Records           : {result.plc_records} (valid={result.plc_format_valid})",
        f"Max Temp Diff (K)     : {result.max_temp_diff_k:.4f}",
        f"Max Wind Spd Diff(m/s): {result.max_ws_diff_mps:.4f}",
        f"Max Press Diff (mb)   : {result.max_press_diff_mb:.4f}",
        f"Missing Codes Summary : {result.missing_summary}",
        f"Issues                : {result.issues if result.issues else 'None'}",
    ]
    report_text = "\n".join(report_lines) + "\n"
    report_file = paths.logs_dir / f"{stem}_aermet_analysis.txt"
    report_file.write_text(report_text, encoding="utf-8")
    (paths.verifier_reports_dir / f"{stem}_aermet_analysis.txt").write_text(report_text, encoding="utf-8")
    result.report_path = report_file

    logger.info("AERMET Analysis Report saved: %s", report_file)
    return result
