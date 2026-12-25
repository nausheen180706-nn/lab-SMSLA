"""Unit and integration tests for Lab SMSLA Excel to AERMOD (.sfc / .plc) converter."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import openpyxl

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from main import convert_excel_to_aermod  # noqa: E402


def _create_sample_lab_excel(path: Path) -> None:
    """Create a realistic multi-sheet laboratory meteorological .xlsx report."""
    wb = openpyxl.Workbook()

    # Sheet 1: Banner row + headers with units + valid measurements + 1 missing humidity
    ws1 = wb.active
    ws1.title = "Station_Log_Day1"
    ws1.append(["SMSLA LABORATORY METEOROLOGICAL REPORT"])
    ws1.append([
        "Date & Time",
        "Temp (°C)",
        "Wind Spd (km/h)",
        "Wind Dir (deg)",
        "RH (%)",
        "Air Pressure (hPa)",
        "Rainfall (mm)",
        "Sensor Height (m)",
    ])
    ws1.append(["2026-12-01 00:00:00", 24.5, 10.8, 180.0, 65, 1012.4, 0.0, 10.0])
    ws1.append(["2026-12-01 01:00:00", 23.8, 7.2, 195.0, None, 1012.0, 1.4, 10.0])

    # Sheet 2: Empty notes sheet (should be skipped cleanly)
    ws2 = wb.create_sheet("Empty_Notes")
    ws2.append(["Notes only"])

    wb.save(path)


def _create_invalid_lab_excel(path: Path, bad_type: str = "non_numeric") -> None:
    """Create an invalid .xlsx report to verify validation catches errors."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Invalid_Data"
    if bad_type == "non_numeric":
        ws.append(["Timestamp", "Temperature (°C)", "Wind Speed (m/s)"])
        ws.append(["2026-12-01 00:00:00", "BAD_VAL", 3.5])
    elif bad_type == "out_of_range":
        ws.append(["Timestamp", "Humidity (%)", "Wind Speed (m/s)"])
        ws.append(["2026-12-01 00:00:00", 145.0, 3.5])
    elif bad_type == "missing_timestamp":
        ws.append(["Temperature (°C)", "Wind Speed (m/s)"])
        ws.append([25.0, 3.5])
    elif bad_type == "unsupported_unit":
        ws.append(["Timestamp", "Temperature (XYZ)", "Wind Speed (m/s)"])
        ws.append(["2026-12-01 00:00:00", 25.0, 3.5])
    wb.save(path)


class TestLabExcelConverter(unittest.TestCase):
    def test_convert_both_sfc_and_plc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_xlsx = tmp_dir / "sample_lab_report.xlsx"
            sfc_dir = tmp_dir / "output" / "generated_sfc"
            plc_dir = tmp_dir / "output" / "generated_plc"

            _create_sample_lab_excel(sample_xlsx)
            original_mtime = sample_xlsx.stat().st_mtime

            outputs = convert_excel_to_aermod(
                excel_path=sample_xlsx,
                mode="both",
                sfc_dir=sfc_dir,
                plc_dir=plc_dir,
            )

            self.assertEqual(len(outputs), 2)
            sfc_path = sfc_dir / "sample_lab_report.sfc"
            plc_path = plc_dir / "sample_lab_report.plc"
            self.assertTrue(sfc_path.exists())
            self.assertTrue(plc_path.exists())

            # Original file preserved
            self.assertEqual(sample_xlsx.stat().st_mtime, original_mtime)

            # Validate SFC content: header + 2 data lines; km/h -> m/s (10.8 / 3.6 = 3.00); °C -> K (24.5 + 273.15 = 297.65 -> 297.6)
            sfc_lines = sfc_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(sfc_lines), 3)
            self.assertIn("VERSION: 21112", sfc_lines[0])
            self.assertIn("3.00", sfc_lines[1])
            self.assertIn("297.6", sfc_lines[1])
            # Row 2 had missing humidity -> AERMET missing code 999 (never invented)
            self.assertIn(" 999 ", sfc_lines[2])

            # Validate PLC content: 2 data lines with °C preserved (24.5, 23.8)
            plc_lines = plc_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(plc_lines), 2)
            self.assertIn("24.5", plc_lines[0])
            self.assertIn("3.00", plc_lines[0])
            self.assertIn("23.8", plc_lines[1])

    def test_convert_sfc_only_and_plc_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_xlsx = tmp_dir / "single_mode.xlsx"
            sfc_dir = tmp_dir / "output" / "generated_sfc"
            plc_dir = tmp_dir / "output" / "generated_plc"
            _create_sample_lab_excel(sample_xlsx)

            sfc_only = convert_excel_to_aermod(sample_xlsx, mode="sfc", sfc_dir=sfc_dir, plc_dir=plc_dir)
            self.assertEqual(len(sfc_only), 1)
            self.assertEqual(sfc_only[0].suffix, ".sfc")
            self.assertFalse((plc_dir / "single_mode.plc").exists())

            plc_only = convert_excel_to_aermod(sample_xlsx, mode="plc", sfc_dir=sfc_dir, plc_dir=plc_dir)
            self.assertEqual(len(plc_only), 1)
            self.assertEqual(plc_only[0].suffix, ".plc")

    def test_convert_csv_with_bom_and_banner(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_csv = tmp_dir / "weather_station.csv"
            sfc_dir = tmp_dir / "output" / "generated_sfc"
            plc_dir = tmp_dir / "output" / "generated_plc"

            csv_content = (
                "\ufeffSMSLA WEATHER STATION;;;;;;\n"
                "Date & Time;Temp - °C;Avg Wind Speed - km/h;Prevailing Wind Dir;Hum - %;Barometer - mm Hg;Rain - mm\n"
                "12-03-2026 0.00;27.0;7.2;NNE;82;764.5;0.0\n"
                "12-03-2026 0.05;27.5;--;NE;83;764.5;0.2\n"
            )
            sample_csv.write_bytes(csv_content.encode("utf-8-sig"))

            outputs = convert_excel_to_aermod(
                excel_path=sample_csv,
                mode="both",
                sfc_dir=sfc_dir,
                plc_dir=plc_dir,
            )
            self.assertEqual(len(outputs), 2)
            sfc_lines = (sfc_dir / "weather_station.sfc").read_text(encoding="utf-8").strip().splitlines()
            plc_lines = (plc_dir / "weather_station.plc").read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(sfc_lines), 3)
            self.assertEqual(len(plc_lines), 2)
            # NNE -> 22.5 deg, 7.2 km/h -> 2.00 m/s, 764.5 mm Hg -> 1019 mb
            self.assertIn("2.00", sfc_lines[1])
            self.assertIn("22.5", sfc_lines[1])
            self.assertIn("1019", sfc_lines[1])
            # Row 2 had "--" for wind speed -> AERMET missing code 999.00
            self.assertIn("999.00", sfc_lines[2])

    def test_validation_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for idx, kind in enumerate(["non_numeric", "out_of_range", "missing_timestamp", "unsupported_unit"]):
                bad_file = tmp_dir / f"bad_{idx}.xlsx"
                _create_invalid_lab_excel(bad_file, bad_type=kind)
                with self.assertRaises(ValueError, msg=f"Expected ValueError for {kind}"):
                    convert_excel_to_aermod(
                        bad_file,
                        mode="both",
                        sfc_dir=tmp_dir / "sfc",
                        plc_dir=tmp_dir / "plc",
                    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
