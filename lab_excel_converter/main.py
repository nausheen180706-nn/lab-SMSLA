"""Terminal-based Laboratory Excel to AERMOD (.sfc / .plc) File Converter."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from converter.aermet_analyzer import AermetPaths, analyze_aermod_outputs
from converter.column_mapper import (
    load_aliases,
    load_semantic_model,
    map_worksheet_columns,
)
from converter.excel_parser import SUPPORTED_INPUT_EXTENSIONS, parse_excel_workbook
from converter.plc_generator import generate_plc_file
from converter.sfc_generator import generate_sfc_file
from converter.validator import validate_mapped_dataframe

try:
    from api import app  # noqa: F401
except Exception:
    app = None

WORKSPACE_ROOT = BASE_DIR.parent
AERMET_PATHS = AermetPaths.from_project_root(WORKSPACE_ROOT)
ALIASES_PATH = BASE_DIR / "aliases.json"
SEMANTIC_MODEL_DIR = BASE_DIR / "models" / "semantic_model"
DEFAULT_INPUT_DIR = BASE_DIR / "input_test"
OUTPUT_DIR = BASE_DIR / "output"
SFC_OUTPUT_DIR = OUTPUT_DIR / "generated_sfc"
PLC_OUTPUT_DIR = OUTPUT_DIR / "generated_plc"

logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
)
logger = logging.getLogger("lab_excel_converter")


def convert_excel_to_aermod(
    excel_path: Path,
    mode: str,
    sfc_dir: Path = SFC_OUTPUT_DIR,
    plc_dir: Path = PLC_OUTPUT_DIR,
    aliases_path: Path = ALIASES_PATH,
    semantic_model_dir: Path = SEMANTIC_MODEL_DIR,
    aermet_paths: AermetPaths = AERMET_PATHS,
    run_aermet_exe: bool = False,
) -> list[Path]:
    """
    Parse, map, validate, and convert an Excel report (.xlsx / .xls)
    into .sfc and/or .plc files.
    """
    if mode not in {"sfc", "plc", "both"}:
        raise ValueError(f"Invalid conversion mode '{mode}'. Expected 'sfc', 'plc', or 'both'.")

    workbook = parse_excel_workbook(excel_path)
    if not workbook.worksheets:
        raise ValueError(
            f"No relevant data worksheets found in '{excel_path.name}'. "
            f"Skipped sheets: {workbook.skipped_sheets}"
        )

    alias_lookup = load_aliases(aliases_path)
    semantic_model = load_semantic_model(semantic_model_dir)

    validated_frames: list[pd.DataFrame] = []
    merged_units: dict[str, str] = {}
    all_errors: list[str] = []

    for ws in workbook.worksheets:
        mapping, report = map_worksheet_columns(
            source_columns=list(ws.dataframe.columns),
            alias_lookup=alias_lookup,
            semantic_model=semantic_model,
        )
        logger.info("Column mapping for sheet '%s':", ws.sheet_name)
        for entry in report:
            logger.info(
                "  %s -> %s (%s, confidence=%.2f)",
                entry.source_column,
                entry.target_column,
                entry.method,
                entry.confidence,
            )

        mapped_df = ws.dataframe.rename(columns=mapping).copy()
        canonical_units: dict[str, str] = {}
        for src_col, unit in ws.detected_units.items():
            canonical_col = mapping.get(src_col, src_col)
            canonical_units[canonical_col] = unit

        validation = validate_mapped_dataframe(mapped_df, canonical_units, ws.sheet_name)
        for warn in validation.warnings:
            logger.warning(warn)

        if not validation.is_valid:
            all_errors.extend(validation.errors)
        else:
            validated_frames.append(mapped_df)
            merged_units.update(canonical_units)

    if all_errors:
        for err in all_errors:
            logger.error(err)
        raise ValueError("Validation failed:\n" + "\n".join(all_errors))

    combined_df = pd.concat(validated_frames, ignore_index=True)

    generated_files: list[Path] = []
    stem = excel_path.stem
    sfc_path: Path | None = None
    plc_path: Path | None = None

    if mode in {"sfc", "both"}:
        sfc_path = generate_sfc_file(combined_df, sfc_dir / f"{stem}.sfc", units=merged_units)
        logger.info("Generated SFC file: %s", sfc_path)
        generated_files.append(sfc_path)

    if mode in {"plc", "both"}:
        plc_path = generate_plc_file(combined_df, plc_dir / f"{stem}.plc", units=merged_units)
        logger.info("Generated PLC file: %s", plc_path)
        generated_files.append(plc_path)

    analysis = analyze_aermod_outputs(
        input_df=combined_df,
        stem=stem,
        paths=aermet_paths,
        sfc_path=sfc_path,
        plc_path=plc_path,
        units=merged_units,
        run_aermet_exe=run_aermet_exe,
    )
    if analysis.issues:
        for issue in analysis.issues:
            logger.warning("AERMET analysis issue: %s", issue)
    else:
        logger.info(
            "AERMET analysis passed (SFC=%d records, PLC=%d records, max_temp_diff=%.4f K, max_ws_diff=%.4f m/s).",
            analysis.sfc_records,
            analysis.plc_records,
            analysis.max_temp_diff_k,
            analysis.max_ws_diff_mps,
        )

    return generated_files


def prompt_excel_path(input_dir: Path = DEFAULT_INPUT_DIR) -> Path | None:
    """Prompt the user to enter an Excel/CSV file path or pick from input_test/."""
    available = (
        sorted(
            p for p in input_dir.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS
        )
        if input_dir.exists()
        else []
    )
    if available:
        print("\nAvailable files in input_test/:")
        for idx, file_path in enumerate(available, start=1):
            print(f"  {idx}. {file_path.name}")

    while True:
        raw = input("\nEnter file path (.xlsx / .xls / .csv) or number from list (q to cancel): ").strip()
        if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
            raw = raw[1:-1].strip()
        if raw.lower() == "q":
            return None
        if raw.isdigit() and available and 1 <= int(raw) <= len(available):
            return available[int(raw) - 1]
        candidate = Path(raw)
        if not candidate.exists() or not candidate.is_file():
            print(f"[ERROR] File does not exist: {candidate}")
            continue
        if candidate.suffix.lower() not in SUPPORTED_INPUT_EXTENSIONS:
            print(f"[ERROR] Unsupported file '{candidate.suffix}'. Accepted: .xlsx, .xls, .csv.")
            continue
        return candidate


def run_interactive_menu() -> None:
    """Display the terminal menu and process user selections."""
    mode_map = {
        "1": "sfc",
        "2": "plc",
        "3": "both",
    }

    while True:
        print("\n=============================================================")
        print("LABORATORY EXCEL TO AERMOD FILE CONVERTER")
        print("=============================================================\n")
        print("1. Excel to SFC")
        print("2. Excel to PLC")
        print("3. Generate Both SFC and PLC")
        print("4. Exit\n")

        choice = input("Enter your choice (1-4): ").strip()
        if choice == "4":
            print("Exiting converter.")
            break
        if choice not in mode_map:
            print("[ERROR] Invalid choice. Please enter 1, 2, 3, or 4.")
            continue

        excel_path = prompt_excel_path()
        if excel_path is None:
            continue

        try:
            generated = convert_excel_to_aermod(excel_path=excel_path, mode=mode_map[choice])
            print("\nConversion completed successfully:")
            for out_file in generated:
                print(f"  -> {out_file}")
        except Exception as exc:
            print(f"\n[ERROR] Conversion aborted: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Laboratory Excel (.xlsx / .xls) to AERMOD (.sfc / .plc) Converter."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Path to an .xlsx or .xls file for non-interactive conversion.",
    )
    parser.add_argument(
        "--mode",
        choices=["sfc", "plc", "both"],
        default="both",
        help="Output mode when --input is provided (default: both).",
    )
    parser.add_argument(
        "--run-aermet",
        action="store_true",
        help="Attempt to run AERMET/executable/aermet.exe on staged files in AERMET/working/.",
    )
    parser.add_argument(
        "--pipeline",
        action="store_true",
        help="Run the full orchestrated environmental pipeline (AERMET + AERMAP + ML Converter + Verifier).",
    )
    parser.add_argument(
        "--dashboard",
        action="store_true",
        help="Launch the local web dashboard for uploading reports, viewing comparisons, and downloading outputs.",
    )
    args = parser.parse_args()

    if args.dashboard:
        from dashboard import serve_dashboard
        serve_dashboard()
        return

    if args.input is None:
        run_interactive_menu()
    elif args.pipeline:
        from converter.environmental_pipeline import run_environmental_pipeline
        try:
            res = run_environmental_pipeline(
                input_path=args.input,
                mode=args.mode,
                run_aermet_exe=True,
            )
            print(f"Pipeline Status   : {res.status}")
            print(f"Observations      : {res.observation_count}")
            print(f"Missing Values    : {res.anomaly_report.missing_value_count}")
            print(f"Anomalies         : {res.anomaly_report.anomaly_count}")
            print(f"AERMET Status     : {res.aermet_result.status if res.aermet_result else 'NOT_RUN'}")
            print(f"AERMAP Status     : {res.aermap_result.status if res.aermap_result else 'NOT_RUN'}")
            print(f"Processing Time   : {res.processing_time_sec:.3f}s")
            if res.generated_sfc:
                print(f"Generated SFC     : {res.generated_sfc}")
            if res.generated_plc:
                print(f"Generated PLC     : {res.generated_plc}")
            print(f"Pipeline Log      : {res.log_path}")
        except Exception as exc:
            logger.error("Pipeline failed: %s", exc)
            sys.exit(1)
    else:
        try:
            generated = convert_excel_to_aermod(
                excel_path=args.input,
                mode=args.mode,
                run_aermet_exe=args.run_aermet,
            )
            for out_file in generated:
                print(f"Generated: {out_file}")
        except Exception as exc:
            logger.error("Conversion failed: %s", exc)
            sys.exit(1)


if __name__ == "__main__":
    main()
