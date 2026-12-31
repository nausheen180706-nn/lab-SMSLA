"""FastAPI REST backend for SMSLA Environmental Intelligence & Report Conversion System."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = BASE_DIR.parent
VERIFIER_ROOT = WORKSPACE_ROOT / "verifier"

for p in (BASE_DIR, VERIFIER_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from converter.aermap_runner import (  # noqa: E402
    AermapTerrainConfig,
    build_aermap_runstream,
    detect_aermap_version,
    discover_aermap_executable,
    inspect_aermap_resources,
    run_aermap,
)
from converter.aermet_runner import (  # noqa: E402
    detect_aermet_version,
    discover_aermet_executable,
    inspect_aermet_resources,
    run_aermet,
)
from converter.aermod_runner import (  # noqa: E402
    AermodRunConfig,
    build_aermod_runstream,
    detect_aermod_version,
    discover_aermod_executable,
    inspect_aermod_resources,
    run_aermod,
)
from converter.anomaly_detector import detect_anomalies  # noqa: E402
from converter.column_mapper import load_aliases, load_semantic_model, map_worksheet_columns  # noqa: E402
from converter.config_loader import PipelineConfig, load_pipeline_config  # noqa: E402
from converter.dem_inspector import (  # noqa: E402
    check_points_in_dem_bounds,
    discover_dem_files,
    inspect_dem_metadata,
)
from converter.environmental_pipeline import PipelineRunResult, run_environmental_pipeline  # noqa: E402
from converter.excel_parser import SUPPORTED_INPUT_EXTENSIONS, parse_excel_workbook  # noqa: E402
from converter.validator import parse_timestamps, validate_mapped_dataframe  # noqa: E402

logger = logging.getLogger("smsla.api")

app = FastAPI(
    title="SMSLA Environmental Intelligence & Report Conversion API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_EXECUTOR = ThreadPoolExecutor(max_workers=2)
_ANALYSES: dict[str, dict[str, Any]] = {}
_JOBS: dict[str, dict[str, Any]] = {}
_FILE_REGISTRY: dict[str, Path] = {}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Capture unhandled exceptions, log full traceback to logs/, and return a safe HTTP 500."""
    cfg = _get_config()
    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    err_log = cfg.logs_dir / "api_errors.log"
    tb = traceback.format_exc()
    entry = f"[{datetime.now(timezone.utc).isoformat()}] {request.method} {request.url.path}\n{tb}\n"
    try:
        with err_log.open("a", encoding="utf-8") as f:
            f.write(entry)
    except OSError:
        pass
    logger.error("Unhandled API error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Check backend logs for details."},
    )


def _get_config() -> PipelineConfig:
    return load_pipeline_config(workspace_root=WORKSPACE_ROOT)


def _register_file(path: Path) -> str:
    resolved = path.resolve()
    file_id = hashlib.sha1(str(resolved).encode("utf-8")).hexdigest()[:16]
    _FILE_REGISTRY[file_id] = resolved
    return file_id


def _is_within_workspace(path: Path, cfg: PipelineConfig) -> bool:
    try:
        path.resolve().relative_to(cfg.workspace_root.resolve())
        return True
    except ValueError:
        return False


def _file_entry(path: Path, category: str) -> dict[str, Any]:
    stat = path.stat()
    return {
        "file_id": _register_file(path),
        "name": path.name,
        "extension": path.suffix.lower(),
        "category": category,
        "size_bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
    }


def _analyze_input_file(file_path: Path, cfg: PipelineConfig, job_id: str | None = None) -> dict[str, Any]:
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")
    if file_path.suffix.lower() not in SUPPORTED_INPUT_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported extension '{file_path.suffix}'. Supported: {sorted(SUPPORTED_INPUT_EXTENSIONS)}",
        )

    workbook = parse_excel_workbook(file_path)
    if not workbook.worksheets:
        raise HTTPException(
            status_code=400,
            detail=f"No valid data sheets found in '{file_path.name}'. Skipped: {workbook.skipped_sheets}",
        )

    aliases = load_aliases(cfg.aliases_path)
    semantic_model = load_semantic_model(cfg.semantic_model_dir)

    raw_frames: list[pd.DataFrame] = []
    mapped_frames: list[pd.DataFrame] = []
    mapping_report: list[dict[str, Any]] = []
    merged_units: dict[str, str] = {}
    warnings: list[str] = []
    errors: list[str] = []

    for ws in workbook.worksheets:
        mapping, report = map_worksheet_columns(
            source_columns=list(ws.dataframe.columns),
            alias_lookup=aliases,
            semantic_model=semantic_model,
        )
        for m in report:
            mapping_report.append({
                "sheet": ws.sheet_name,
                "source": m.source_column,
                "target": m.target_column,
                "method": m.method,
                "confidence": round(float(m.confidence), 3),
            })

        raw_frames.append(ws.dataframe)
        mapped_df = ws.dataframe.rename(columns=mapping).copy()
        canonical_units: dict[str, str] = {}
        for src_col, unit in ws.detected_units.items():
            canonical_units[mapping.get(src_col, src_col)] = unit

        val = validate_mapped_dataframe(mapped_df, canonical_units, ws.sheet_name)
        warnings.extend(val.warnings)
        if not val.is_valid:
            errors.extend(val.errors)
        mapped_frames.append(mapped_df)
        merged_units.update(canonical_units)

    combined_raw = pd.concat(raw_frames, ignore_index=True)
    combined_mapped = pd.concat(mapped_frames, ignore_index=True)
    anomaly_rep = detect_anomalies(
        raw_df=combined_raw,
        mapped_df=combined_mapped,
        model_path=cfg.isolation_forest_model_path,
        features_path=cfg.isolation_forest_features_path,
    )

    # Build time-series preview (up to 120 points) for Recharts
    ts_series = parse_timestamps(combined_mapped) if "timestamp" in combined_mapped.columns else None
    chart_rows: list[dict[str, Any]] = []
    numeric_cols = [c for c in ("temperature", "humidity", "wind_speed", "wind_direction", "pressure", "solar_radiation", "rainfall") if c in combined_mapped.columns]
    sample_df = combined_mapped.head(120)
    for idx, row in sample_df.iterrows():
        item: dict[str, Any] = {
            "index": int(idx) + 1,
            "timestamp": ts_series.iloc[idx].strftime("%Y-%m-%d %H:%M") if ts_series is not None and pd.notna(ts_series.iloc[idx]) else str(idx + 1),
        }
        for col in numeric_cols:
            val = pd.to_numeric(row.get(col), errors="coerce")
            item[col] = round(float(val), 3) if pd.notna(val) else None
        chart_rows.append(item)

    first_ws = workbook.worksheets[0]
    preview_rows = first_ws.dataframe.head(10).fillna("").astype(str).to_dict(orient="records")
    detected_params = sorted({m["target"] for m in mapping_report if m["target"] != "(unmapped)"})

    jid = job_id or f"{file_path.stem}_{uuid.uuid4().hex[:8]}"
    analysis = {
        "job_id": jid,
        "file_name": file_path.name,
        "file_path": str(file_path.resolve()),
        "file_id": _register_file(file_path),
        "file_size_bytes": file_path.stat().st_size,
        "sheets": [ws.sheet_name for ws in workbook.worksheets],
        "skipped_sheets": workbook.skipped_sheets,
        "row_count": len(combined_mapped),
        "column_count": len(first_ws.dataframe.columns),
        "columns": [str(c) for c in first_ws.dataframe.columns],
        "detected_parameters": detected_params,
        "detected_units": merged_units,
        "mapping_report": mapping_report,
        "missing_value_count": anomaly_rep.missing_value_count,
        "duplicate_timestamp_count": anomaly_rep.duplicate_timestamp_count,
        "anomaly_count": anomaly_rep.anomaly_count,
        "anomaly_model_loaded": anomaly_rep.model_loaded,
        "anomaly_notes": anomaly_rep.notes,
        "validation_errors": errors,
        "validation_warnings": warnings,
        "is_valid": len(errors) == 0,
        "preview_rows": preview_rows,
        "chart_series": chart_rows,
    }
    _ANALYSES[jid] = analysis
    return analysis


class PathAnalyzeRequest(BaseModel):
    file_path: str


class ConversionStartRequest(BaseModel):
    job_id: str | None = None
    file_name: str | None = None
    mode: str = Field(default="both", pattern="^(sfc|plc|both)$")
    run_aermet_exe: bool = True
    station_meta: dict[str, Any] | None = None
    terrain_cfg: AermapRunRequest | None = None
    aermod_cfg: AermodRunRequest | None = None


class AermetRunRequest(BaseModel):
    job_id: str | None = None
    file_name: str | None = None
    site_id: str = "99999"
    latitude: str = "00.00N"
    longitude: str = "000.00E"
    anemometer_height_m: float = 10.0


class AermapRunRequest(BaseModel):
    stem: str = "aermap_ui_run"
    datatype: str = "DEM"
    datafiles: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    receptors: list[list[float]] = Field(default_factory=list)
    anchor_xy: list[float] | None = None
    title: str = "SMSLA AERMAP Terrain Run"


class AermodRunRequest(BaseModel):
    stem: str = "aermod_ui_run"
    sfc_file_id: str | None = None
    pfl_file_id: str | None = None
    aermap_rou_file_id: str | None = None
    pollutant_id: str = "OTHER"
    averaging_periods: list[str] = Field(default_factory=lambda: ["1", "24"])
    sources: list[dict[str, Any]] = Field(default_factory=list)
    receptors: list[list[float]] = Field(default_factory=list)


def _serialize_pipeline_result(res: PipelineRunResult) -> dict[str, Any]:
    downloads: list[dict[str, Any]] = []
    if res.generated_sfc and res.generated_sfc.exists():
        downloads.append(_file_entry(res.generated_sfc, "sfc"))
    if res.aermet_result and res.aermet_result.pfl_valid and res.aermet_result.pfl_path:
        downloads.append(_file_entry(res.aermet_result.pfl_path, "pfl"))
    if res.generated_plc and res.generated_plc.exists():
        downloads.append(_file_entry(res.generated_plc, "plc"))
    if res.aermap_result and res.aermap_result.receptor_out_path and res.aermap_result.receptor_out_path.exists():
        downloads.append(_file_entry(res.aermap_result.receptor_out_path, "aermap"))
    if res.generated_aermod and res.generated_aermod.exists():
        downloads.append(_file_entry(res.generated_aermod, "aermod"))
    for _, rpath in res.report_paths.items():
        rp = Path(rpath)
        if rp.exists():
            downloads.append(_file_entry(rp, "report"))

    log_text = res.log_path.read_text(encoding="utf-8", errors="ignore") if res.log_path and res.log_path.exists() else ""

    return {
        "job_id": res.job_id,
        "input_file": res.input_file.name,
        "status": res.status,
        "processing_time_sec": res.processing_time_sec,
        "observation_count": res.observation_count,
        "detected_parameters": res.detected_parameters,
        "missing_value_count": res.anomaly_report.missing_value_count,
        "duplicate_timestamp_count": res.anomaly_report.duplicate_timestamp_count,
        "anomaly_count": res.anomaly_report.anomaly_count,
        "aermet": {
            "status": res.aermet_result.status if res.aermet_result else "NOT_RUN",
            "version": res.aermet_result.version if res.aermet_result else None,
            "executable_path": str(res.aermet_result.executable_path) if res.aermet_result and res.aermet_result.executable_path else None,
            "exit_code": res.aermet_result.exit_code if res.aermet_result else None,
            "sfc_valid": res.aermet_result.sfc_valid if res.aermet_result else False,
            "pfl_valid": res.aermet_result.pfl_valid if res.aermet_result else False,
            "missing_requirements": res.aermet_result.missing_requirements if res.aermet_result else [],
            "fatal_messages": res.aermet_result.fatal_messages if res.aermet_result else [],
            "issues": res.aermet_result.issues if res.aermet_result else [],
        },
        "aermap": {
            "status": res.aermap_result.status if res.aermap_result else "NOT_RUN",
            "version": res.aermap_result.version if res.aermap_result else None,
            "executable_path": str(res.aermap_result.executable_path) if res.aermap_result and res.aermap_result.executable_path else None,
            "exit_code": res.aermap_result.exit_code if res.aermap_result else None,
            "command_args": res.aermap_result.command_args if res.aermap_result else [],
            "started_at_utc": res.aermap_result.started_at_utc if res.aermap_result else "",
            "ended_at_utc": res.aermap_result.ended_at_utc if res.aermap_result else "",
            "inp_preview": res.aermap_result.inp_preview if res.aermap_result else "",
            "missing_requirements": res.aermap_result.missing_requirements if res.aermap_result else [],
            "issues": res.aermap_result.issues if res.aermap_result else [],
        },
        "aermod": {
            "status": res.aermod_result.status if res.aermod_result else "NOT_RUN",
            "version": res.aermod_result.version if res.aermod_result else None,
            "executable_path": str(res.aermod_result.executable_path) if res.aermod_result and res.aermod_result.executable_path else None,
            "exit_code": res.aermod_result.exit_code if res.aermod_result else None,
            "command_args": res.aermod_result.command_args if res.aermod_result else [],
            "started_at_utc": res.aermod_result.started_at_utc if res.aermod_result else "",
            "ended_at_utc": res.aermod_result.ended_at_utc if res.aermod_result else "",
            "inp_preview": res.aermod_result.inp_preview if res.aermod_result else "",
            "concentration_summary": res.aermod_result.concentration_summary if res.aermod_result else {},
            "missing_requirements": res.aermod_result.missing_requirements if res.aermod_result else [],
            "issues": res.aermod_result.issues if res.aermod_result else [],
        },
        "stage_results": res.stage_results,
        "verification": res.verification_report,
        "downloads": downloads,
        "log_text": log_text,
        "errors": res.errors,
        "warnings": res.warnings,
    }


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    """Structured health check for backend, directories, ML models, and executables."""
    cfg = _get_config()
    aermet_exe = discover_aermet_executable(cfg)
    aermap_exe = discover_aermap_executable(cfg)
    aermod_exe = discover_aermod_executable(cfg)
    return {
        "status": "ok",
        "version": app.version,
        "directories": {
            "input_test": (BASE_DIR / "input_test").exists(),
            "output_sfc": cfg.output_sfc_dir.exists(),
            "output_plc": cfg.output_plc_dir.exists(),
            "logs": cfg.logs_dir.exists(),
            "verifier": cfg.verifier_root.exists(),
        },
        "models": {
            "semantic_model": cfg.semantic_model_dir.exists(),
            "isolation_forest": cfg.isolation_forest_model_path.exists(),
            "aliases": cfg.aliases_path.exists(),
            "templates": cfg.templates_path.exists(),
        },
        "executables": {
            "aermet": aermet_exe is not None,
            "aermap": aermap_exe is not None,
            "aermod": aermod_exe is not None,
        },
    }


@app.get("/api/system/status")
def system_status() -> dict[str, Any]:
    cfg = _get_config()
    aermet_exe = discover_aermet_executable(cfg)
    aermap_exe = discover_aermap_executable(cfg)
    aermod_exe = discover_aermod_executable(cfg)

    history = get_history()
    total_runs = len(history)
    passed = sum(1 for h in history if h.get("verification_status") == "PASS")
    failed = sum(1 for h in history if h.get("verification_status") == "FAIL")
    pending = sum(1 for h in history if h.get("verification_status") == "NOT VERIFIED")

    sfc_count = len(list(cfg.output_sfc_dir.glob("*.sfc"))) if cfg.output_sfc_dir.exists() else 0
    pfl_count = len(list(cfg.aermet_working_dir.rglob("*.pfl"))) if cfg.aermet_working_dir.exists() else 0
    plc_count = len(list(cfg.output_plc_dir.glob("*.plc"))) if cfg.output_plc_dir.exists() else 0
    aermod_count = len(list(cfg.output_aermod_dir.glob("*"))) if cfg.output_aermod_dir.exists() else 0
    input_count = len(list((BASE_DIR / "input_test").glob("*"))) if (BASE_DIR / "input_test").exists() else 0

    return {
        "executables": {
            "aermet": {
                "found": aermet_exe is not None,
                "path": str(aermet_exe) if aermet_exe else None,
                "version": detect_aermet_version(cfg),
                "resources": inspect_aermet_resources(cfg),
            },
            "aermap": {
                "found": aermap_exe is not None,
                "path": str(aermap_exe) if aermap_exe else None,
                "version": detect_aermap_version(cfg),
                "resources": inspect_aermap_resources(cfg),
            },
            "aermod": {
                "found": aermod_exe is not None,
                "path": str(aermod_exe) if aermod_exe else None,
                "version": detect_aermod_version(cfg),
                "resources": inspect_aermod_resources(cfg),
            },
        },
        "metrics": {
            "uploaded_reports": input_count,
            "total_runs": total_runs,
            "successful_conversions": passed,
            "failed_conversions": failed,
            "pending_verifications": pending,
            "generated_sfc": sfc_count,
            "generated_pfl": pfl_count,
            "generated_plc": plc_count,
            "generated_aermod": aermod_count,
        },
    }


@app.post("/api/upload")
async def upload_report(file: UploadFile = File(...)) -> dict[str, Any]:
    cfg = _get_config()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in SUPPORTED_INPUT_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{suffix}'. Accepted: .xlsx, .xls, .csv")

    dest_dir = BASE_DIR / "input_test"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / Path(file.filename).name
    content = await file.read()
    dest_path.write_bytes(content)

    return _analyze_input_file(dest_path, cfg)


@app.post("/api/analyze-path")
def analyze_path(req: PathAnalyzeRequest) -> dict[str, Any]:
    cfg = _get_config()
    raw = req.file_path.strip().strip('"').strip("'")
    if not raw:
        raise HTTPException(status_code=400, detail="file_path is required.")
    return _analyze_input_file(Path(raw), cfg)


@app.get("/api/analysis/{job_id}")
def get_analysis(job_id: str) -> dict[str, Any]:
    if job_id in _ANALYSES:
        return _ANALYSES[job_id]
    cfg = _get_config()
    candidate = BASE_DIR / "input_test" / job_id
    if candidate.exists() and candidate.is_file():
        return _analyze_input_file(candidate, cfg, job_id=job_id)
    raise HTTPException(status_code=404, detail=f"Analysis not found for '{job_id}'.")


def _resolve_dem_path(raw: str, cfg: PipelineConfig) -> Path:
    p = Path(raw.strip())
    if not p.is_absolute():
        p = (cfg.aermap_terrain_data_dir / p).resolve()
    else:
        p = p.resolve()
    if not _is_within_workspace(p, cfg):
        raise HTTPException(status_code=403, detail="DEM path must reside within project workspace.")
    return p


def _build_terrain_cfg(req: AermapRunRequest | None, cfg: PipelineConfig | None = None) -> AermapTerrainConfig | None:
    if req is None or not req.datafiles:
        return None
    anchor = (
        (
            float(req.anchor_xy[0]),
            float(req.anchor_xy[1]),
            float(req.anchor_xy[2]),
            float(req.anchor_xy[3]),
            int(req.anchor_xy[4]),
            int(req.anchor_xy[5]),
        )
        if req.anchor_xy and len(req.anchor_xy) == 6
        else (
            (
                float(cfg.raw["aermap"]["default_anchor"]["x_user"]),
                float(cfg.raw["aermap"]["default_anchor"]["y_user"]),
                float(cfg.raw["aermap"]["default_anchor"]["x_utm"]),
                float(cfg.raw["aermap"]["default_anchor"]["y_utm"]),
                int(cfg.raw["aermap"]["default_anchor"]["zone"]),
                int(cfg.raw["aermap"]["default_anchor"]["nada"]),
            )
            if cfg is not None
            else (413268.0, 1448395.0, 413268.0, 1448395.0, 44, 0)
        )
    )
    resolved_files = [_resolve_dem_path(p, cfg) if cfg is not None else Path(p.strip()) for p in req.datafiles if p.strip()]
    return AermapTerrainConfig(
        datatype=req.datatype,
        datafiles=resolved_files,
        anchor_xy=anchor,
        sources=req.sources,
        discrete_receptors=[(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2],
        title=req.title,
    )


def _build_aermod_cfg(req: AermodRunRequest | None) -> AermodRunConfig | None:
    if req is None:
        return None
    has_any = bool(req.sources or req.receptors or req.sfc_file_id or req.aermap_rou_file_id)
    if not has_any:
        return None
    return AermodRunConfig(
        sfc_path=_FILE_REGISTRY.get(req.sfc_file_id or ""),
        pfl_path=_FILE_REGISTRY.get(req.pfl_file_id or ""),
        aermap_rou_path=_FILE_REGISTRY.get(req.aermap_rou_file_id or ""),
        sources=req.sources,
        receptors=[(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2],
        pollutant_id=req.pollutant_id,
        averaging_periods=req.averaging_periods,
    )


def _run_conversion_job(
    job_id: str,
    input_path: Path,
    mode: str,
    run_aermet_exe: bool,
    station_meta: dict[str, Any] | None,
    terrain_cfg: AermapTerrainConfig | None,
    aermod_cfg: AermodRunConfig | None,
) -> None:
    cfg = _get_config()
    _JOBS[job_id]["status"] = "RUNNING"
    _JOBS[job_id]["stage"] = "Executing environmental pipeline..."
    try:
        res = run_environmental_pipeline(
            input_path=input_path,
            mode=mode,
            config=cfg,
            run_aermet_exe=run_aermet_exe,
            terrain_cfg=terrain_cfg,
            aermod_cfg=aermod_cfg,
            station_meta=station_meta,
            job_id=job_id,
        )
        _JOBS[job_id]["status"] = "COMPLETED"
        _JOBS[job_id]["stage"] = "Completed"
        _JOBS[job_id]["result"] = _serialize_pipeline_result(res)
    except Exception as exc:
        logger.exception("Pipeline job %s failed", job_id)
        _JOBS[job_id]["status"] = "FAILED"
        _JOBS[job_id]["stage"] = "Failed"
        _JOBS[job_id]["error"] = str(exc)


@app.post("/api/conversion/start")
def start_conversion(req: ConversionStartRequest) -> dict[str, Any]:
    cfg = _get_config()
    input_path: Path | None = None
    if req.job_id and req.job_id in _ANALYSES:
        input_path = Path(_ANALYSES[req.job_id]["file_path"])
    elif req.file_name:
        candidate = BASE_DIR / "input_test" / Path(req.file_name).name
        if candidate.exists():
            input_path = candidate

    if input_path is None or not input_path.exists():
        raise HTTPException(status_code=404, detail="Input file not found. Upload or select a valid report first.")

    terrain_cfg = _build_terrain_cfg(req.terrain_cfg, cfg)
    aermod_cfg = _build_aermod_cfg(req.aermod_cfg)
    run_id = f"{input_path.stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:6]}"
    _JOBS[run_id] = {
        "job_id": run_id,
        "input_file": input_path.name,
        "status": "QUEUED",
        "stage": "Queued for processing",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "result": None,
        "error": None,
    }
    _EXECUTOR.submit(
        _run_conversion_job,
        run_id,
        input_path,
        req.mode,
        req.run_aermet_exe,
        req.station_meta,
        terrain_cfg,
        aermod_cfg,
    )
    return {"job_id": run_id, "status": "QUEUED"}


@app.get("/api/conversion/status/{job_id}")
def conversion_status(job_id: str) -> dict[str, Any]:
    if job_id not in _JOBS:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return _JOBS[job_id]


@app.post("/api/aermet/validate")
def api_validate_aermet(req: AermetRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    exe = discover_aermet_executable(cfg)
    analysis = _ANALYSES.get(req.job_id or "")
    input_path = Path(analysis["file_path"]) if analysis else (BASE_DIR / "input_test" / Path(req.file_name or "").name)
    errors: list[str] = []
    warnings: list[str] = []
    if exe is None:
        errors.append("aermet.exe not found in AERMET/executable/.")
    if not input_path.exists() or not input_path.is_file():
        errors.append("Valid weather report (.xlsx/.xls/.csv) is required.")
    elif analysis and not analysis.get("is_valid"):
        errors.extend(analysis.get("validation_errors", []))
    if analysis:
        params = set(analysis.get("detected_parameters", []))
        for req_p in ("temperature", "wind_speed", "wind_direction"):
            if req_p not in params:
                errors.append(f"Missing required meteorological parameter: {req_p}.")
    warnings.append("Upper-air sounding file not attached; AERMET ONSITE will run without UPPERAIR unless provided.")
    return {
        "valid": len(errors) == 0,
        "executable_found": exe is not None,
        "executable_path": str(exe) if exe else None,
        "version": detect_aermet_version(cfg),
        "errors": errors,
        "warnings": warnings,
    }


@app.post("/api/aermet/run")
def api_run_aermet(req: AermetRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    analysis = _ANALYSES.get(req.job_id or "")
    input_path = Path(analysis["file_path"]) if analysis else (BASE_DIR / "input_test" / Path(req.file_name or "").name)
    if not input_path.exists() or not input_path.is_file():
        raise HTTPException(status_code=404, detail="Valid weather report file is required to run AERMET.")

    workbook = parse_excel_workbook(input_path)
    aliases = load_aliases(cfg.aliases_path)
    mapping, _ = map_worksheet_columns(list(workbook.worksheets[0].dataframe.columns), aliases)
    mapped_df = workbook.worksheets[0].dataframe.rename(columns=mapping)
    units = {mapping.get(k, k): v for k, v in workbook.worksheets[0].detected_units.items()}

    res = run_aermet(
        df=mapped_df,
        stem=f"{input_path.stem}_aermet",
        config=cfg,
        units=units,
        station_meta={
            "site_id": req.site_id,
            "latitude": req.latitude,
            "longitude": req.longitude,
            "anemometer_height_m": req.anemometer_height_m,
        },
    )
    return {
        "status": res.status,
        "version": res.version,
        "executable_path": str(res.executable_path) if res.executable_path else None,
        "exit_code": res.exit_code,
        "command_args": res.command_args,
        "started_at_utc": res.started_at_utc,
        "ended_at_utc": res.ended_at_utc,
        "execution_time_sec": res.execution_time_sec,
        "sfc_valid": res.sfc_valid,
        "pfl_valid": res.pfl_valid,
        "sfc_file": _file_entry(res.sfc_path, "aermet_sfc") if res.sfc_path and res.sfc_path.exists() else None,
        "pfl_file": _file_entry(res.pfl_path, "aermet_pfl") if res.pfl_path and res.pfl_path.exists() else None,
        "missing_requirements": res.missing_requirements,
        "fatal_messages": res.fatal_messages,
        "warning_messages": res.warning_messages,
        "issues": res.issues,
        "log_text": res.log_path.read_text(encoding="utf-8", errors="ignore") if res.log_path and res.log_path.exists() else "",
        "report_text": res.report_path.read_text(encoding="utf-8", errors="ignore")[:8000] if res.report_path and res.report_path.exists() else "",
        "message_text": res.message_path.read_text(encoding="utf-8", errors="ignore")[:8000] if res.message_path and res.message_path.exists() else "",
    }


@app.get("/api/aermap/status")
def api_aermap_status() -> dict[str, Any]:
    cfg = _get_config()
    exe = discover_aermap_executable(cfg)
    dem_files = discover_dem_files(cfg.aermap_terrain_data_dir)
    return {
        "executable_found": exe is not None,
        "executable_path": str(exe) if exe else None,
        "version": detect_aermap_version(cfg),
        "terrain_data_dir": str(cfg.aermap_terrain_data_dir),
        "default_dem": str(cfg.aermap_default_dem) if cfg.aermap_default_dem.exists() else None,
        "dem_files": dem_files,
        "default_anchor": cfg.raw["aermap"].get("default_anchor", {}),
    }


@app.get("/api/aermap/dem-info")
def api_aermap_dem_info(dem_path: str | None = None, sample_elevation: bool = True) -> dict[str, Any]:
    cfg = _get_config()
    target = _resolve_dem_path(dem_path, cfg) if dem_path else cfg.aermap_default_dem
    return inspect_dem_metadata(target, sample_elevation=sample_elevation)


@app.post("/api/aermap/validate")
def api_aermap_validate(req: AermapRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    if not req.datafiles:
        return {"valid": False, "errors": ["No DEM/terrain file specified."], "dem_metadata": []}
    zone = int(req.anchor_xy[4]) if req.anchor_xy and len(req.anchor_xy) >= 5 else int(cfg.raw["aermap"]["default_anchor"].get("zone", 44))
    pts: list[tuple[float, float]] = [(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2]
    for s in req.sources:
        pts.append((float(s["x"]), float(s["y"])))

    errors: list[str] = []
    warnings: list[str] = []
    metas: list[dict[str, Any]] = []
    for raw_p in req.datafiles:
        target = _resolve_dem_path(raw_p, cfg)
        meta = inspect_dem_metadata(target, sample_elevation=False)
        metas.append(meta)
        if not meta.get("readable"):
            errors.append(meta.get("error", f"Unreadable DEM: {raw_p}"))
            continue
        warnings.extend(meta.get("warnings", []))
        ok, cov_errs = check_points_in_dem_bounds(pts, zone, meta)
        if not ok:
            errors.extend(cov_errs)
    if not pts:
        errors.append("At least one source or receptor coordinate (UTM X, Y) is required.")
    return {"valid": len(errors) == 0, "errors": errors, "warnings": warnings, "dem_metadata": metas}


@app.get("/api/aermap/results")
def api_aermap_results() -> dict[str, Any]:
    cfg = _get_config()
    reports: list[dict[str, Any]] = []
    if cfg.verifier_reports_dir.exists():
        for rp in sorted(cfg.verifier_reports_dir.glob("*_aermap_verification.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                reports.append(json.loads(rp.read_text(encoding="utf-8")))
            except Exception:
                continue
    return {"reports": reports}


@app.post("/api/aermap/preview")
def api_preview_aermap(req: AermapRunRequest) -> dict[str, str]:
    cfg = _get_config()
    terrain_cfg = _build_terrain_cfg(req, cfg) or AermapTerrainConfig(
        datatype=req.datatype,
        datafiles=[_resolve_dem_path(p, cfg) for p in req.datafiles if p.strip()],
        sources=req.sources,
        discrete_receptors=[(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2],
        title=req.title,
    )
    return {"runstream": build_aermap_runstream(req.stem, terrain_cfg, cfg)}


@app.post("/api/aermap/run")
def api_run_aermap(req: AermapRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    terrain_cfg = _build_terrain_cfg(req, cfg)

    res = run_aermap(stem=req.stem, config=cfg, terrain_cfg=terrain_cfg)
    return {
        "status": res.status,
        "version": res.version,
        "executable_path": str(res.executable_path) if res.executable_path else None,
        "exit_code": res.exit_code,
        "command_args": res.command_args,
        "started_at_utc": res.started_at_utc,
        "ended_at_utc": res.ended_at_utc,
        "execution_time_sec": res.execution_time_sec,
        "receptor_output_valid": res.receptor_output_valid,
        "receptor_file": _file_entry(res.receptor_out_path, "aermap") if res.receptor_out_path and res.receptor_out_path.exists() else None,
        "source_file": _file_entry(res.source_out_path, "aermap") if res.source_out_path and res.source_out_path.exists() else None,
        "verification_report_file": _file_entry(res.verification_report_path, "report") if res.verification_report_path and res.verification_report_path.exists() else None,
        "dem_metadata": res.dem_metadata,
        "inp_preview": res.inp_preview,
        "missing_requirements": res.missing_requirements,
        "issues": res.issues,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "log_text": res.log_path.read_text(encoding="utf-8", errors="ignore") if res.log_path and res.log_path.exists() else "",
    }


@app.post("/api/aermod/validate")
def api_validate_aermod(req: AermodRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    exe = discover_aermod_executable(cfg)
    sfc_path = _FILE_REGISTRY.get(req.sfc_file_id or "")
    pfl_path = _FILE_REGISTRY.get(req.pfl_file_id or "")
    rou_path = _FILE_REGISTRY.get(req.aermap_rou_file_id or "")
    errors: list[str] = []
    if exe is None:
        errors.append("aermod.exe not found in AERMOD/executable/.")
    if sfc_path is None or not sfc_path.exists():
        errors.append("Valid EPA AERMET .SFC surface meteorological file is required for AERMOD.")
    if pfl_path is None or not pfl_path.exists():
        errors.append("Valid EPA AERMET .PFL profile meteorological file (PROFFILE) is required for AERMOD.")
    if not req.sources:
        errors.append("At least one emission source (SO pathway) is required for AERMOD.")
    if not req.receptors and (rou_path is None or not rou_path.exists()):
        errors.append("Receptor coordinates or validated AERMAP .rou output required for AERMOD.")
    return {
        "valid": len(errors) == 0,
        "executable_found": exe is not None,
        "executable_path": str(exe) if exe else None,
        "version": detect_aermod_version(cfg),
        "errors": errors,
    }


@app.post("/api/aermod/preview")
def api_preview_aermod(req: AermodRunRequest) -> dict[str, str]:
    run_cfg = AermodRunConfig(
        sfc_path=_FILE_REGISTRY.get(req.sfc_file_id or ""),
        pfl_path=_FILE_REGISTRY.get(req.pfl_file_id or ""),
        aermap_rou_path=_FILE_REGISTRY.get(req.aermap_rou_file_id or ""),
        sources=req.sources,
        receptors=[(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2],
        pollutant_id=req.pollutant_id,
        averaging_periods=req.averaging_periods,
    )
    return {"runstream": build_aermod_runstream(req.stem, run_cfg)}


@app.post("/api/aermod/run")
def api_run_aermod(req: AermodRunRequest) -> dict[str, Any]:
    cfg = _get_config()
    sfc_path = _FILE_REGISTRY.get(req.sfc_file_id or "")
    pfl_path = _FILE_REGISTRY.get(req.pfl_file_id or "")
    rou_path = _FILE_REGISTRY.get(req.aermap_rou_file_id or "")

    run_cfg = AermodRunConfig(
        sfc_path=sfc_path,
        pfl_path=pfl_path,
        aermap_rou_path=rou_path,
        sources=req.sources,
        receptors=[(float(r[0]), float(r[1])) for r in req.receptors if len(r) >= 2],
        pollutant_id=req.pollutant_id,
        averaging_periods=req.averaging_periods,
    )
    res = run_aermod(stem=req.stem, config=cfg, run_cfg=run_cfg)
    return {
        "status": res.status,
        "version": res.version,
        "executable_path": str(res.executable_path) if res.executable_path else None,
        "exit_code": res.exit_code,
        "command_args": res.command_args,
        "started_at_utc": res.started_at_utc,
        "ended_at_utc": res.ended_at_utc,
        "execution_time_sec": res.execution_time_sec,
        "output_valid": res.output_valid,
        "fatal_error_count": res.fatal_error_count,
        "warning_count": res.warning_count,
        "concentration_summary": res.concentration_summary,
        "inp_preview": res.inp_preview,
        "missing_requirements": res.missing_requirements,
        "issues": res.issues,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "plot_files": [_file_entry(p, "aermod") for p in res.plot_files if p.exists()],
        "out_file": _file_entry(res.out_path, "aermod") if res.out_path and res.out_path.exists() else None,
        "sum_file": _file_entry(res.sum_path, "aermod") if res.sum_path and res.sum_path.exists() else None,
        "log_text": res.log_path.read_text(encoding="utf-8", errors="ignore") if res.log_path and res.log_path.exists() else "",
    }


@app.post("/api/verification/run")
def api_run_verification() -> dict[str, Any]:
    cfg = _get_config()
    from comparison_engine.comparison_runner import run_verification  # type: ignore

    return run_verification(cfg.verifier_root)


@app.get("/api/verification/report/{job_id}")
def get_verification_report(job_id: str) -> dict[str, Any]:
    if job_id in _JOBS and _JOBS[job_id].get("result"):
        return _JOBS[job_id]["result"]["verification"]
    cfg = _get_config()
    report_file = cfg.verifier_reports_dir / "detailed_report.json"
    if report_file.exists():
        return json.loads(report_file.read_text(encoding="utf-8"))
    return {"status": "NOT VERIFIED", "overall_passed": False, "comparisons": []}


@app.get("/api/files")
def list_files() -> dict[str, Any]:
    cfg = _get_config()
    groups = [
        ("input", BASE_DIR / "input_test"),
        ("sfc", cfg.output_sfc_dir),
        ("plc", cfg.output_plc_dir),
        ("aermap", cfg.output_aermap_dir),
        ("aermod", cfg.output_aermod_dir),
        ("report", cfg.verifier_reports_dir),
    ]
    files: list[dict[str, Any]] = []
    for category, folder in groups:
        if folder.exists():
            for item in sorted(folder.iterdir()):
                if item.is_file():
                    files.append(_file_entry(item, category))
    if cfg.aermet_working_dir.exists():
        for sfc_item in sorted(cfg.aermet_working_dir.rglob("*_aermet.sfc")):
            if sfc_item.is_file():
                files.append(_file_entry(sfc_item, "aermet_sfc"))
        for pfl_item in sorted(cfg.aermet_working_dir.rglob("*_aermet.pfl")):
            if pfl_item.is_file():
                files.append(_file_entry(pfl_item, "aermet_pfl"))
    return {"files": files}


@app.get("/api/download/{file_id}")
def download_file(file_id: str) -> FileResponse:
    cfg = _get_config()
    target = _FILE_REGISTRY.get(file_id)
    if target is None or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    if not _is_within_workspace(target, cfg):
        raise HTTPException(status_code=403, detail="Access denied outside workspace.")
    return FileResponse(path=str(target), filename=target.name)


@app.get("/api/history")
def get_history() -> list[dict[str, Any]]:
    cfg = _get_config()
    if not cfg.logs_dir.exists():
        return []
    entries: list[dict[str, Any]] = []
    for log_file in sorted(cfg.logs_dir.glob("*_pipeline.log"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            payload = json.loads(log_file.read_text(encoding="utf-8"))
            payload["log_file"] = log_file.name
            entries.append(payload)
        except Exception:
            continue
    return entries


@app.get("/api/upper-air/status")
def get_upper_air_status() -> dict[str, Any]:
    from converter.igra_parser import parse_igra_file
    ua_dir = BASE_DIR / "upper_air_data"
    if not ua_dir.exists():
        return {"files": []}
    files = []
    for p in sorted(ua_dir.glob("*-data.txt"), key=lambda x: x.stat().st_mtime, reverse=True):
        summary = parse_igra_file(p).to_dict()
        summary["filename"] = p.name
        summary["size_bytes"] = p.stat().st_size
        files.append(summary)
    return {"files": files}


@app.post("/api/upper-air/fetch")
def fetch_upper_air_endpoint(station_id: str = "INM00043346", year: int = 2026, refresh: bool = False) -> dict[str, Any]:
    from converter.igra_parser import parse_igra_file
    from fetch_upper_air import fetch_upper_air
    ua_dir = BASE_DIR / "upper_air_data"
    cached = ua_dir / f"{station_id}-data.txt"
    if not cached.exists() or refresh:
        try:
            fetch_upper_air(station_id=station_id, year=year)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Failed to fetch NOAA IGRA data: {exc}") from exc
    if not cached.exists():
        raise HTTPException(status_code=404, detail=f"IGRA data file not found for {station_id}.")
    summary = parse_igra_file(cached).to_dict()
    summary["filename"] = cached.name
    summary["cached"] = not refresh
    return summary
