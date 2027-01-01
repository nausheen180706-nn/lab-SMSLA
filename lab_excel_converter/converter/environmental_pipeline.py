"""Central orchestration module coordinating ML converter, AERMET, AERMAP, and Verifier."""

from __future__ import annotations

import json
import logging
import shutil
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from converter.aermap_runner import AermapExecutionResult, AermapTerrainConfig, run_aermap
from converter.aermet_runner import AermetExecutionResult, run_aermet
from converter.aermod_runner import AermodExecutionResult, AermodRunConfig, run_aermod
from converter.anomaly_detector import AnomalyReport, detect_anomalies
from converter.column_mapper import (
    MappingEntry,
    load_aliases,
    load_semantic_model,
    map_worksheet_columns,
)
from converter.config_loader import PipelineConfig, load_pipeline_config
from converter.excel_parser import parse_excel_workbook
from converter.plc_generator import generate_plc_file
from converter.sfc_generator import generate_sfc_file, parse_aermet_stage3_sfc
from converter.validator import validate_mapped_dataframe

logger = logging.getLogger(__name__)


@dataclass
class PipelineRunResult:
    """Complete summary of an end-to-end environmental processing run."""

    input_file: Path
    stem: str
    status: str  # "PASS", "PARTIAL PASS", "FAIL", "NOT VERIFIED"
    processing_time_sec: float
    observation_count: int
    detected_parameters: list[str]
    mapping_report: list[dict[str, Any]]
    anomaly_report: AnomalyReport
    job_id: str = ""
    input_preview: dict[str, Any] = field(default_factory=dict)
    aermet_result: AermetExecutionResult | None = None
    aermap_result: AermapExecutionResult | None = None
    aermod_result: AermodExecutionResult | None = None
    generated_sfc: Path | None = None
    generated_plc: Path | None = None
    generated_aermod: Path | None = None
    stage_results: list[dict[str, Any]] = field(default_factory=list)
    verification_report: dict[str, Any] = field(default_factory=dict)
    report_paths: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    log_path: Path | None = None


def generate_reference_outputs(
    df: pd.DataFrame,
    stem: str,
    config: PipelineConfig,
    units: dict[str, str] | None = None,
    station_meta: dict[str, Any] | None = None,
    terrain_cfg: AermapTerrainConfig | None = None,
    upperair_file: Path | None = None,
    surface_file: Path | None = None,
) -> dict[str, Any]:
    """
    Generate genuine reference outputs through AERMET and/or AERMAP,
    validate them, record versions/metadata, and save valid references to verifier/expected_output/.
    """
    aermet_res = run_aermet(
        df=df,
        stem=stem,
        config=config,
        units=units,
        station_meta=station_meta,
        upperair_file=upperair_file,
        surface_file=surface_file,
    )

    saved_refs: dict[str, str] = {}
    if aermet_res.status == "SUCCESS" and aermet_res.sfc_valid and aermet_res.sfc_path:
        exp_sfc_dir = config.resolve(config.raw["verifier"]["expected_sfc_rel"])
        exp_sfc_dir.mkdir(parents=True, exist_ok=True)
        dest = exp_sfc_dir / f"{stem}_reference.sfc"
        shutil.copy2(aermet_res.sfc_path, dest)
        saved_refs["sfc"] = str(dest)

    if aermet_res.status == "SUCCESS" and aermet_res.pfl_valid and aermet_res.pfl_path:
        exp_pfl_dir = config.resolve(config.raw["verifier"]["expected_pfl_rel"])
        exp_pfl_dir.mkdir(parents=True, exist_ok=True)
        dest = exp_pfl_dir / f"{stem}_reference.pfl"
        shutil.copy2(aermet_res.pfl_path, dest)
        saved_refs["pfl"] = str(dest)

    aermap_res: AermapExecutionResult | None = None
    if terrain_cfg is not None:
        aermap_res = run_aermap(stem=stem, config=config, terrain_cfg=terrain_cfg)
        if aermap_res.status == "SUCCESS" and aermap_res.receptor_output_valid and aermap_res.receptor_out_path:
            exp_aermap_dir = config.resolve(config.raw["verifier"]["expected_aermap_rel"])
            exp_aermap_dir.mkdir(parents=True, exist_ok=True)
            dest = exp_aermap_dir / f"{stem}_reference.rou"
            shutil.copy2(aermap_res.receptor_out_path, dest)
            saved_refs["aermap"] = str(dest)

    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "stem": stem,
        "aermet": {
            "version": aermet_res.version,
            "status": aermet_res.status,
            "exit_code": aermet_res.exit_code,
            "sfc_valid": aermet_res.sfc_valid,
            "pfl_valid": aermet_res.pfl_valid,
            "missing_requirements": aermet_res.missing_requirements,
            "fatal_messages": aermet_res.fatal_messages,
        },
        "aermap": (
            {
                "version": aermap_res.version,
                "status": aermap_res.status,
                "exit_code": aermap_res.exit_code,
                "receptor_output_valid": aermap_res.receptor_output_valid,
                "missing_requirements": aermap_res.missing_requirements,
            }
            if aermap_res is not None
            else {"status": "SKIPPED", "reason": "No terrain configuration provided."}
        ),
        "saved_references": saved_refs,
    }
    config.logs_dir.mkdir(parents=True, exist_ok=True)
    meta_path = config.logs_dir / f"{stem}_reference_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "aermet_result": aermet_res,
        "aermap_result": aermap_res,
        "saved_references": saved_refs,
        "metadata_path": str(meta_path),
    }


def _invoke_verifier(
    config: PipelineConfig,
    sfc_actual: Path | None,
    plc_actual: Path | None,
    aermap_actual: Path | None = None,
    aermod_actual: Path | None = None,
    sfc_expected: Path | None = None,
    pfl_expected: Path | None = None,
    plc_expected: Path | None = None,
    aermap_expected: Path | None = None,
    aermod_expected: Path | None = None,
) -> dict[str, Any]:
    """Invoke the independent verifier module on the generated vs. expected outputs."""
    verifier_root = config.verifier_root
    if str(verifier_root) not in sys.path:
        sys.path.insert(0, str(verifier_root))

    from comparison_engine.comparison_runner import run_verification  # type: ignore

    return run_verification(
        verifier_root=verifier_root,
        exp_sfc=sfc_expected,
        act_sfc=sfc_actual,
        exp_pfl=pfl_expected,
        act_pfl=None,
        exp_plc=plc_expected,
        act_plc=plc_actual,
        exp_aermap=aermap_expected,
        act_aermap=aermap_actual,
        exp_aermod=aermod_expected,
        act_aermod=aermod_actual,
        allow_default_expected=False,
    )


def run_environmental_pipeline(
    input_path: Path,
    mode: str = "both",
    config: PipelineConfig | None = None,
    run_aermet_exe: bool = True,
    terrain_cfg: AermapTerrainConfig | None = None,
    aermod_cfg: AermodRunConfig | None = None,
    station_meta: dict[str, Any] | None = None,
    upperair_file: Path | None = None,
    surface_file: Path | None = None,
    job_id: str | None = None,
) -> PipelineRunResult:
    """
    Execute the complete environmental processing pipeline:
    Parse -> Map -> Clean/Normalize -> Anomaly Detect -> Validate ->
    Pipeline A (AERMET) + Pipeline B (AERMAP) + Pipeline C (ML Converter) +
    Pipeline D (AERMOD) -> Automated Verifier -> Reports.
    """
    start_t = time.perf_counter()
    cfg = config or load_pipeline_config()
    if upperair_file is None:
        ua_dir = Path(__file__).resolve().parents[1] / "upper_air_data"
        if ua_dir.exists():
            ua_files = sorted(ua_dir.glob("*-data.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
            if ua_files:
                upperair_file = ua_files[0]
    stem = input_path.stem
    run_job_id = job_id or f"{stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:6]}"

    workbook = parse_excel_workbook(input_path)
    if not workbook.worksheets:
        raise ValueError(
            f"No relevant data worksheets found in '{input_path.name}'. "
            f"Skipped: {workbook.skipped_sheets}"
        )

    first_ws = workbook.worksheets[0]
    input_preview = {
        "sheets": [ws.sheet_name for ws in workbook.worksheets],
        "skipped_sheets": workbook.skipped_sheets,
        "columns": [str(c) for c in first_ws.dataframe.columns],
        "detected_units": dict(first_ws.detected_units),
        "sample_rows": first_ws.dataframe.head(5).fillna("").astype(str).to_dict(orient="records"),
    }

    alias_lookup = load_aliases(cfg.aliases_path)
    semantic_model = load_semantic_model(cfg.semantic_model_dir)

    raw_frames: list[pd.DataFrame] = []
    validated_frames: list[pd.DataFrame] = []
    merged_units: dict[str, str] = {}
    mapping_entries: list[MappingEntry] = []
    warnings: list[str] = []
    errors: list[str] = []

    for ws in workbook.worksheets:
        mapping, report = map_worksheet_columns(
            source_columns=list(ws.dataframe.columns),
            alias_lookup=alias_lookup,
            semantic_model=semantic_model,
        )
        mapping_entries.extend(report)
        raw_frames.append(ws.dataframe)

        mapped_df = ws.dataframe.rename(columns=mapping).copy()
        canonical_units: dict[str, str] = {}
        for src_col, unit in ws.detected_units.items():
            canonical_col = mapping.get(src_col, src_col)
            canonical_units[canonical_col] = unit

        validation = validate_mapped_dataframe(mapped_df, canonical_units, ws.sheet_name)
        warnings.extend(validation.warnings)
        if not validation.is_valid:
            errors.extend(validation.errors)
        else:
            validated_frames.append(mapped_df)
            merged_units.update(canonical_units)

    if errors:
        raise ValueError("Validation failed:\n" + "\n".join(errors))

    combined_raw = pd.concat(raw_frames, ignore_index=True)
    combined_df = pd.concat(validated_frames, ignore_index=True)

    anomaly_rep = detect_anomalies(
        raw_df=combined_raw,
        mapped_df=combined_df,
        model_path=cfg.isolation_forest_model_path,
        features_path=cfg.isolation_forest_features_path,
    )

    detected_params = sorted({
        e.target_column for e in mapping_entries if e.target_column != "(unmapped)"
    })

    # Pipeline A: AERMET reference generation (run first so valid Stage 3 values can enrich SFC)
    aermet_res: AermetExecutionResult | None = None
    sfc_expected: Path | None = None
    pfl_expected: Path | None = None
    stage3_values: dict[tuple[int, int, int, int], dict[str, float | int]] | None = None
    if run_aermet_exe:
        ref_info = generate_reference_outputs(
            df=combined_df,
            stem=run_job_id,
            config=cfg,
            units=merged_units,
            station_meta=station_meta,
            terrain_cfg=None,
            upperair_file=upperair_file,
            surface_file=surface_file,
        )
        aermet_res = ref_info["aermet_result"]
        if "sfc" in ref_info["saved_references"]:
            sfc_expected = Path(ref_info["saved_references"]["sfc"])
        if "pfl" in ref_info["saved_references"]:
            pfl_expected = Path(ref_info["saved_references"]["pfl"])
        if aermet_res and aermet_res.status == "SUCCESS" and aermet_res.sfc_valid and aermet_res.sfc_path:
            stage3_values = parse_aermet_stage3_sfc(aermet_res.sfc_path)

    # Pipeline C: ML Converter outputs
    sfc_path: Path | None = None
    plc_path: Path | None = None
    if mode in {"sfc", "both"}:
        effective_station = {**cfg.raw["aermet"].get("default_station", {}), **(station_meta or {})}
        sfc_path = generate_sfc_file(
            combined_df,
            cfg.output_sfc_dir / f"{stem}.sfc",
            units=merged_units,
            station_meta=effective_station,
            aggregate_hourly=True,
            epa_format=True,
            stage3_values=stage3_values,
        )
        act_sfc_dir = cfg.resolve(cfg.raw["verifier"]["actual_sfc_rel"])
        act_sfc_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sfc_path, act_sfc_dir / sfc_path.name)

    if mode in {"plc", "both"}:
        plc_path = generate_plc_file(combined_df, cfg.output_plc_dir / f"{stem}.plc", units=merged_units)
        act_plc_dir = cfg.resolve(cfg.raw["verifier"]["actual_plc_rel"])
        act_plc_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(plc_path, act_plc_dir / plc_path.name)

    # Pipeline B: AERMAP terrain processing (only if terrain configuration provided)
    aermap_res = run_aermap(stem=run_job_id, config=cfg, terrain_cfg=terrain_cfg)
    aermap_actual: Path | None = None
    if aermap_res.status == "SUCCESS" and aermap_res.receptor_out_path:
        cfg.output_aermap_dir.mkdir(parents=True, exist_ok=True)
        aermap_actual = cfg.output_aermap_dir / aermap_res.receptor_out_path.name
        shutil.copy2(aermap_res.receptor_out_path, aermap_actual)

    # Pipeline D: AERMOD dispersion modeling (only if AERMOD configuration provided)
    if aermod_cfg is not None:
        if aermod_cfg.sfc_path is None and aermet_res and aermet_res.sfc_valid and aermet_res.sfc_path:
            aermod_cfg.sfc_path = aermet_res.sfc_path
        if aermod_cfg.pfl_path is None and aermet_res and aermet_res.pfl_valid and aermet_res.pfl_path:
            aermod_cfg.pfl_path = aermet_res.pfl_path
        if aermod_cfg.aermap_rou_path is None and aermap_res.status == "SUCCESS" and aermap_res.receptor_out_path:
            aermod_cfg.aermap_rou_path = aermap_res.receptor_out_path
        if aermod_cfg.aermap_sou_path is None and aermap_res.status == "SUCCESS" and aermap_res.source_out_path:
            aermod_cfg.aermap_sou_path = aermap_res.source_out_path

    aermod_res = run_aermod(stem=run_job_id, config=cfg, run_cfg=aermod_cfg)
    if (
        aermod_cfg is not None
        and aermod_cfg.sfc_path is None
        and aermet_res is not None
        and aermet_res.status != "SUCCESS"
    ):
        aermod_res.missing_requirements.append(
            f"Upstream EPA AERMET did not succeed (status: {aermet_res.status}); custom converter .sfc is not substituted."
        )
    aermod_actual: Path | None = None
    if aermod_res.status == "SUCCESS" and aermod_res.plot_files:
        cfg.output_aermod_dir.mkdir(parents=True, exist_ok=True)
        aermod_actual = cfg.output_aermod_dir / f"{run_job_id}_{aermod_res.plot_files[0].name}"
        shutil.copy2(aermod_res.plot_files[0], aermod_actual)

    # Automated Verification Engine
    verification = _invoke_verifier(
        config=cfg,
        sfc_actual=sfc_path,
        plc_actual=plc_path,
        aermap_actual=aermap_actual,
        aermod_actual=aermod_actual,
        sfc_expected=sfc_expected,
        pfl_expected=pfl_expected,
    )
    ver_status = verification.get("status", "NOT VERIFIED")
    if ver_status == "PASS" and (
        (aermet_res and aermet_res.status in {"BLOCKED", "FAILED"})
        or (terrain_cfg is not None and aermap_res.status in {"BLOCKED", "FAILED"})
        or (aermod_cfg is not None and aermod_res.status in {"BLOCKED", "FAILED", "INSUFFICIENT_DATA"})
    ):
        ver_status = "PARTIAL PASS"

    stage_results = [
        {"stage": 1, "name": "Input Excel/CSV Validation", "status": "SUCCESS", "outputs": [str(input_path)]},
        {
            "stage": 2,
            "name": "Meteorological Data Processing & Validation",
            "status": "SUCCESS",
            "warnings": warnings,
            "outputs": [str(p) for p in (sfc_path, plc_path) if p],
        },
        {
            "stage": 3,
            "name": "EPA AERMET Execution",
            "status": aermet_res.status if aermet_res else "SKIPPED",
            "executable_path": str(aermet_res.executable_path) if aermet_res and aermet_res.executable_path else None,
            "version": aermet_res.version if aermet_res else None,
            "return_code": aermet_res.exit_code if aermet_res else None,
            "log_path": str(aermet_res.log_path) if aermet_res and aermet_res.log_path else None,
            "errors": (aermet_res.issues + aermet_res.fatal_messages) if aermet_res else [],
        },
        {
            "stage": 4,
            "name": "EPA SFC/PFL Output Validation",
            "status": "SUCCESS" if (aermet_res and aermet_res.sfc_valid) else (aermet_res.status if aermet_res else "SKIPPED"),
            "outputs": [str(p) for p in (aermet_res.sfc_path, aermet_res.pfl_path) if p] if aermet_res else [],
        },
        {
            "stage": 5,
            "name": "DEM Discovery & Validation",
            "status": "SUCCESS" if (aermap_res.dem_metadata and all(m.get("readable") for m in aermap_res.dem_metadata)) else aermap_res.status,
            "outputs": [m.get("file_path") for m in aermap_res.dem_metadata if m.get("file_path")],
        },
        {
            "stage": 6,
            "name": "Source/Receptor Coordinate Validation",
            "status": "SUCCESS" if terrain_cfg is not None and not aermap_res.missing_requirements else aermap_res.status,
            "errors": aermap_res.missing_requirements,
        },
        {
            "stage": 7,
            "name": "EPA AERMAP Execution",
            "status": aermap_res.status,
            "executable_path": str(aermap_res.executable_path) if aermap_res.executable_path else None,
            "version": aermap_res.version,
            "return_code": aermap_res.exit_code,
            "log_path": str(aermap_res.log_path) if aermap_res.log_path else None,
            "errors": aermap_res.issues,
        },
        {
            "stage": 8,
            "name": "AERMAP Terrain Output Validation",
            "status": "SUCCESS" if aermap_res.receptor_output_valid else aermap_res.status,
            "outputs": [str(p) for p in (aermap_res.receptor_out_path, aermap_res.source_out_path) if p],
        },
        {
            "stage": 9,
            "name": "AERMOD Runstream Validation",
            "status": "READY" if (aermod_cfg is not None and not aermod_res.missing_requirements) else aermod_res.status,
            "errors": aermod_res.missing_requirements,
        },
        {
            "stage": 10,
            "name": "EPA AERMOD Execution",
            "status": aermod_res.status,
            "executable_path": str(aermod_res.executable_path) if aermod_res.executable_path else None,
            "version": aermod_res.version,
            "return_code": aermod_res.exit_code,
            "log_path": str(aermod_res.log_path) if aermod_res.log_path else None,
            "outputs": [str(p) for p in aermod_res.plot_files],
            "errors": aermod_res.issues,
        },
        {
            "stage": 11,
            "name": "Final Verification & Report Generation",
            "status": ver_status,
        },
    ]

    elapsed = round(time.perf_counter() - start_t, 3)

    cfg.logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = cfg.logs_dir / f"{run_job_id}_pipeline.log"
    log_payload = {
        "job_id": run_job_id,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input_file": str(input_path),
        "observation_count": len(combined_df),
        "detected_parameters": detected_params,
        "missing_value_count": anomaly_rep.missing_value_count,
        "duplicate_timestamp_count": anomaly_rep.duplicate_timestamp_count,
        "anomaly_count": anomaly_rep.anomaly_count,
        "aermet_status": aermet_res.status if aermet_res else "NOT_RUN",
        "aermap_status": aermap_res.status if aermap_res else "NOT_RUN",
        "aermod_status": aermod_res.status if aermod_res else "NOT_RUN",
        "verification_status": ver_status,
        "processing_time_sec": elapsed,
    }
    log_path.write_text(json.dumps(log_payload, indent=2), encoding="utf-8")

    reports_dir = cfg.verifier_reports_dir
    report_paths = {
        "json": str(reports_dir / "detailed_report.json"),
        "csv": str(reports_dir / "comparison_summary.csv"),
        "html": str(reports_dir / "comparison_report.html"),
    }

    return PipelineRunResult(
        input_file=input_path,
        stem=stem,
        status=ver_status,
        processing_time_sec=elapsed,
        observation_count=len(combined_df),
        detected_parameters=detected_params,
        mapping_report=[
            {
                "source": m.source_column,
                "target": m.target_column,
                "method": m.method,
                "confidence": m.confidence,
            }
            for m in mapping_entries
        ],
        anomaly_report=anomaly_rep,
        job_id=run_job_id,
        input_preview=input_preview,
        aermet_result=aermet_res,
        aermap_result=aermap_res,
        aermod_result=aermod_res,
        generated_sfc=sfc_path,
        generated_plc=plc_path,
        generated_aermod=aermod_actual,
        stage_results=stage_results,
        verification_report=verification,
        report_paths=report_paths,
        errors=errors,
        warnings=warnings,
        log_path=log_path,
    )
