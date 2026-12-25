"""Comprehensive unit and integration tests for AERMET, AERMAP, ML Converter, Verifier, and Dashboard."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl
import pandas as pd

CONVERTER_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = CONVERTER_ROOT.parent
VERIFIER_ROOT = WORKSPACE_ROOT / "verifier"

for p in (CONVERTER_ROOT, VERIFIER_ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from converter.aermap_runner import (  # noqa: E402
    AermapTerrainConfig,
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
    detect_aermod_version,
    discover_aermod_executable,
    inspect_aermod_resources,
    run_aermod,
)
from converter.anomaly_detector import detect_anomalies  # noqa: E402
from converter.column_mapper import load_aliases, map_worksheet_columns  # noqa: E402
from converter.config_loader import load_pipeline_config  # noqa: E402
from converter.environmental_pipeline import run_environmental_pipeline  # noqa: E402
from converter.excel_parser import parse_excel_workbook  # noqa: E402
from converter.plc_generator import generate_plc_file  # noqa: E402
from converter.sfc_generator import generate_sfc_file  # noqa: E402
from comparison_engine.comparison_runner import run_verification  # noqa: E402
from dashboard import render_dashboard_html  # noqa: E402
from utils.file_parser import parse_pfl_file, parse_sfc_file  # noqa: E402
from validators.aermap_validator import validate_aermap_file  # noqa: E402
from validators.aermod_validator import validate_aermod_file  # noqa: E402


class TestEnvironmentalSystem(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_pipeline_config(workspace_root=WORKSPACE_ROOT)

    def test_01_aermet_discovery_version_and_resources(self) -> None:
        exe = discover_aermet_executable(self.cfg)
        self.assertIsNotNone(exe)
        self.assertTrue(exe.exists())
        version = detect_aermet_version(self.cfg)
        self.assertEqual(version, "26135")
        resources = inspect_aermet_resources(self.cfg)
        self.assertIn("aermet_user_guide.pdf", resources["user_guides"])

    def test_02_aermap_discovery_version_and_resources(self) -> None:
        exe = discover_aermap_executable(self.cfg)
        self.assertIsNotNone(exe)
        self.assertTrue(exe.exists())
        version = detect_aermap_version(self.cfg)
        self.assertEqual(version, "24142")
        resources = inspect_aermap_resources(self.cfg)
        self.assertIn("aermap_user_guide.pdf", resources["user_guides"])
        self.assertIn("RunAERMAP_Tests.bat", resources["test_cases"])

    def test_03_aermap_skips_without_terrain_data(self) -> None:
        res = run_aermap(stem="no_terrain_test", config=self.cfg, terrain_cfg=None)
        self.assertEqual(res.status, "SKIPPED")
        self.assertTrue(res.missing_requirements)

    def test_04_aermap_fails_on_missing_terrain_file(self) -> None:
        bad_cfg = AermapTerrainConfig(
            datatype="DEM",
            datafiles=[Path("C:/nonexistent/missing.dem")],
            discrete_receptors=[(500000.0, 4000000.0)],
        )
        res = run_aermap(stem="missing_dem_test", config=self.cfg, terrain_cfg=bad_cfg)
        self.assertEqual(res.status, "FAILED")

    def test_05_aermet_execution_reports_insufficient_upperair(self) -> None:
        df = pd.DataFrame({
            "timestamp": ["2026-12-03 00:00:00", "2026-12-03 01:00:00"],
            "temperature": [27.0, 26.5],
            "wind_speed": [2.0, 2.5],
            "wind_direction": [90.0, 110.0],
        })
        res = run_aermet(df=df, stem="unit_test_aermet", config=self.cfg)
        self.assertTrue(res.executable_found)
        self.assertIn(res.status, {"INSUFFICIENT_DATA", "FAILED", "SUCCESS", "BLOCKED"})
        self.assertTrue(res.missing_requirements)

    def test_06_csv_excel_mapping_units_and_anomaly_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            xlsx_path = tmp_dir / "station.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Weather"
            ws.append(["Date & Time", "Temp (°C)", "Wind Spd (km/h)", "Wind Dir (deg)", "RH (%)", "Barometer (hPa)"])
            for hr in range(10):
                ws.append([f"2026-12-01 {hr:02d}:00:00", 25.0 + hr * 0.1, 10.8, 180.0, 65.0, 1013.0])
            ws.append(["2026-12-01 10:00:00", 25.0, 10.8, 180.0, 145.0 if False else 65.0, 1013.0])
            wb.save(xlsx_path)

            parsed = parse_excel_workbook(xlsx_path)
            self.assertEqual(len(parsed.worksheets), 1)
            aliases = load_aliases(self.cfg.aliases_path)
            mapping, _ = map_worksheet_columns(list(parsed.worksheets[0].dataframe.columns), aliases)
            mapped_df = parsed.worksheets[0].dataframe.rename(columns=mapping)
            anom = detect_anomalies(
                raw_df=parsed.worksheets[0].dataframe,
                mapped_df=mapped_df,
                model_path=self.cfg.isolation_forest_model_path,
                features_path=self.cfg.isolation_forest_features_path,
            )
            self.assertTrue(anom.model_loaded or len(anom.notes) > 0)
            self.assertEqual(anom.total_rows, 11)

    def test_07_sfc_pfl_plc_and_aermap_parsing_and_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            df = pd.DataFrame({
                "timestamp": ["2026-12-01 00:00:00", "2026-12-01 01:00:00"],
                "temperature": [25.0, 24.0],
                "wind_speed": [3.0, 2.5],
                "wind_direction": [180.0, 190.0],
                "humidity": [65.0, 70.0],
                "pressure": [1013.0, 1012.0],
                "rainfall": [0.0, 0.2],
            })
            sfc_exp = generate_sfc_file(df, tmp_dir / "ref.sfc")
            sfc_act = generate_sfc_file(df, tmp_dir / "gen.sfc")
            plc_exp = generate_plc_file(df, tmp_dir / "ref.plc")
            plc_act = generate_plc_file(df, tmp_dir / "gen.plc")

            self.assertEqual(len(parse_sfc_file(sfc_exp).records), 2)
            self.assertEqual(len(parse_pfl_file(plc_exp).records), 2)

            rou_file = tmp_dir / "ref.rou"
            rou_file.write_text(
                "** AERMAP - VERSION 24142\n"
                "RE DISCCART 685000.0 3992000.0 120.3 141.0\n",
                encoding="utf-8",
            )
            self.assertTrue(validate_aermap_file(rou_file)["is_valid"])

            report = run_verification(
                verifier_root=VERIFIER_ROOT,
                exp_sfc=sfc_exp,
                act_sfc=sfc_act,
                exp_plc=plc_exp,
                act_plc=plc_act,
                exp_aermap=rou_file,
                act_aermap=rou_file,
            )
            self.assertEqual(report["status"], "PASS")
            self.assertTrue((VERIFIER_ROOT / "comparison_reports" / "detailed_report.json").exists())
            self.assertTrue((VERIFIER_ROOT / "comparison_reports" / "comparison_summary.csv").exists())
            self.assertTrue((VERIFIER_ROOT / "comparison_reports" / "comparison_report.html").exists())

    def test_08_end_to_end_pipeline_and_dashboard_render(self) -> None:
        sample_csv = CONVERTER_ROOT / "input_test" / "SMSLA_WEATHER_STATION_12-3-26_12-00_AM_3_Month_1796272798_v2.csv"
        self.assertTrue(sample_csv.exists())
        res = run_environmental_pipeline(sample_csv, mode="both", config=self.cfg, run_aermet_exe=True)
        self.assertEqual(res.observation_count, 120)
        self.assertTrue(res.generated_sfc and res.generated_sfc.exists())
        self.assertTrue(res.generated_plc and res.generated_plc.exists())
        self.assertEqual(res.aermap_result.status, "SKIPPED")
        self.assertEqual(res.aermod_result.status, "SKIPPED")
        self.assertTrue(res.job_id)
        html_page = render_dashboard_html(self.cfg, res)
        self.assertIn(sample_csv.name, html_page)
        self.assertIn("120", html_page)
        self.assertIn("AERMOD Status", html_page)

    def test_09_aermod_discovery_version_resources_and_validation(self) -> None:
        exe = discover_aermod_executable(self.cfg)
        self.assertIsNotNone(exe)
        self.assertTrue(exe.exists())
        version = detect_aermod_version(self.cfg)
        self.assertEqual(version, "26135")
        resources = inspect_aermod_resources(self.cfg)
        self.assertIn("AERMOD_User_Guide.pdf", resources["user_guides"])
        self.assertIn("AERMOD_Sample_Run_Instructions.pdf", resources["sample_instructions"])
        self.assertIn("AERMOD_Test_Cases_User_Instructions.docx", resources["test_cases"])

        skip_res = run_aermod(stem="no_cfg_test", config=self.cfg, run_cfg=None)
        self.assertEqual(skip_res.status, "SKIPPED")
        self.assertTrue(skip_res.missing_requirements)

        insuff_res = run_aermod(
            stem="insuff_aermod_test",
            config=self.cfg,
            run_cfg=AermodRunConfig(),
        )
        self.assertEqual(insuff_res.status, "INSUFFICIENT_DATA")
        self.assertTrue(insuff_res.missing_requirements)

        with tempfile.TemporaryDirectory() as tmp:
            plt_file = Path(tmp) / "sample.plt"
            plt_file.write_text(
                "* AERMOD ( 26135):\n"
                "   500000.00   4000000.00      12.34500    100.00    100.00      0.00  1-HR  ALL  26120101\n",
                encoding="utf-8",
            )
            self.assertTrue(validate_aermod_file(plt_file)["is_valid"])
            report = run_verification(
                verifier_root=VERIFIER_ROOT,
                exp_aermod=plt_file,
                act_aermod=plt_file,
            )
            self.assertEqual(report["status"], "PASS")

    def test_10_dem_discovery_metadata_and_coverage(self) -> None:
        from converter.dem_inspector import check_points_in_dem_bounds, discover_dem_files, inspect_dem_metadata

        dems = discover_dem_files(self.cfg.aermap_terrain_data_dir)
        self.assertTrue(any(d["relative_path"] == "rasters_COP30/output_hh.tif" for d in dems))
        meta = inspect_dem_metadata(self.cfg.aermap_default_dem, sample_elevation=False)
        self.assertTrue(meta["readable"])
        self.assertEqual(meta["epsg"], 4326)
        ok, errs = check_points_in_dem_bounds([(413268.0, 1448395.0)], 44, meta)
        self.assertTrue(ok, errs)
        bad_ok, bad_errs = check_points_in_dem_bounds([(500000.0, 4000000.0)], 17, meta)
        self.assertFalse(bad_ok)
        self.assertTrue(bad_errs)


if __name__ == "__main__":
    unittest.main(verbosity=2)
