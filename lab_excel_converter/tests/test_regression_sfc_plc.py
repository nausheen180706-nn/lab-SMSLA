"""Regression tests for Excel-to-SFC and Excel-to-PLC/PFL conversion."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

CONVERTER_ROOT = Path(__file__).resolve().parents[1]
if str(CONVERTER_ROOT) not in sys.path:
    sys.path.insert(0, str(CONVERTER_ROOT))

from converter.plc_generator import generate_plc_file
from converter.sfc_generator import generate_sfc_file
from converter.validator import validate_mapped_dataframe


class TestSfcPlcRegression(unittest.TestCase):
    def test_120_row_5min_aggregates_to_10_hourly_sfc_and_plc(self) -> None:
        """120 five-minute rows spanning 10 hours must produce 10 SFC and 10 PLC records."""
        timestamps = pd.date_range("2026-12-05 00:00", periods=120, freq="5min")
        df = pd.DataFrame({
            "timestamp": timestamps.strftime("%Y-%m-%d %H:%M"),
            "temperature": [25.0] * 120,
            "wind_speed": [3.6] * 120,  # 3.6 km/h = 1.00 m/s
            "wind_direction": ["NE"] * 120,
            "humidity": [80.0] * 120,
            "pressure": [760.0] * 120,  # mm Hg
            "rainfall": [0.0] * 120,
        })
        units = {
            "temperature": "c",
            "wind_speed": "km/h",
            "pressure": "mm hg",
            "rainfall": "mm",
        }
        with tempfile.TemporaryDirectory() as tmp:
            sfc_path = Path(tmp) / "out.sfc"
            plc_path = Path(tmp) / "out.plc"
            generate_sfc_file(df, sfc_path, units=units, aggregate_hourly=True, epa_format=True)
            generate_plc_file(df, plc_path, units=units, default_height=10.0)

            sfc_lines = sfc_path.read_text(encoding="utf-8").strip().splitlines()
            plc_lines = plc_path.read_text(encoding="utf-8").strip().splitlines()

            self.assertEqual(len(sfc_lines) - 1, 24)  # 1 header + 24-hour padded EPA SFC day
            self.assertEqual(len(plc_lines), 10)
            # PLC height must be 10.0 (not 999.0) and top_flag=1
            for line in plc_lines:
                parts = line.split()
                self.assertEqual(float(parts[4]), 10.0)
                self.assertEqual(int(parts[5]), 1)
                self.assertAlmostEqual(float(parts[6]), 45.0, places=1)
                self.assertAlmostEqual(float(parts[7]), 1.00, places=2)
                self.assertAlmostEqual(float(parts[8]), 25.0, places=1)

    def test_wind_direction_circular_mean_across_359_0_boundary(self) -> None:
        """359 deg and 1 deg must average to ~0/360 deg, not 180 deg."""
        df = pd.DataFrame({
            "timestamp": ["2026-12-05 00:00", "2026-12-05 00:05"],
            "temperature": [20.0, 20.0],
            "wind_speed": [2.0, 2.0],
            "wind_direction": [359.0, 1.0],
        })
        with tempfile.TemporaryDirectory() as tmp:
            plc_path = Path(tmp) / "circ.plc"
            generate_plc_file(df, plc_path, units={"wind_speed": "m/s", "temperature": "c"})
            parts = plc_path.read_text(encoding="utf-8").strip().splitlines()[0].split()
            wd = float(parts[6])
            self.assertTrue(wd <= 1.0 or wd >= 359.0, f"Expected ~0/360, got {wd}")

    def test_multilevel_profile_top_flags(self) -> None:
        """Multi-level profile preserves levels in ascending order with top_flag=1 only on highest."""
        df = pd.DataFrame({
            "timestamp": ["2026-12-05 00:00", "2026-12-05 00:00", "2026-12-05 00:00"],
            "height": [50.0, 10.0, 30.0],
            "temperature": [20.0, 22.0, 21.0],
            "wind_speed": [4.0, 2.0, 3.0],
            "wind_direction": [90.0, 90.0, 90.0],
        })
        with tempfile.TemporaryDirectory() as tmp:
            plc_path = Path(tmp) / "multi.plc"
            generate_plc_file(df, plc_path, units={"wind_speed": "m/s", "temperature": "c"})
            lines = plc_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)
            heights = [float(l.split()[4]) for l in lines]
            flags = [int(l.split()[5]) for l in lines]
            self.assertEqual(heights, [10.0, 30.0, 50.0])
            self.assertEqual(flags, [0, 0, 1])

    def test_leap_year_julian_day(self) -> None:
        """2024-12-31 is Julian day 366 (leap year), 2025-12-31 is 365."""
        df = pd.DataFrame({
            "timestamp": ["2024-12-31 00:00", "2025-12-31 00:00"],
            "temperature": [20.0, 20.0],
            "wind_speed": [2.0, 2.0],
            "wind_direction": [90.0, 90.0],
        })
        with tempfile.TemporaryDirectory() as tmp:
            sfc_path = Path(tmp) / "leap.sfc"
            generate_sfc_file(df, sfc_path, units={"wind_speed": "m/s", "temperature": "c"}, epa_format=True)
            lines = sfc_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(int(lines[1].split()[3]), 366)
            self.assertEqual(int(lines[2].split()[3]), 365)

    def test_invalid_timestamp_rejected(self) -> None:
        df = pd.DataFrame({
            "timestamp": ["not-a-date"],
            "temperature": [25.0],
            "wind_speed": [2.0],
            "wind_direction": [90.0],
        })
        res = validate_mapped_dataframe(df, {"temperature": "c", "wind_speed": "m/s"}, "Sheet1")
        self.assertFalse(res.is_valid)

    def test_epa_sfc_24h_fixed_width_ipcode_and_nighttime_albedo(self) -> None:
        """EPA v26135 SFC must emit 24 hourly 175-char records, ipcode=9999 on unmeasured hours, and R=1.00 at night."""
        timestamps = pd.date_range("2026-12-03 00:00", periods=120, freq="5min")
        # Hours 1-6 (72 rows) nighttime solar_radiation=0.0; hours 7-10 (48 rows) daytime solar_radiation=150.0
        srad = [0.0] * 72 + [150.0] * 48
        df = pd.DataFrame({
            "timestamp": timestamps.strftime("%Y-%m-%d %H:%M"),
            "temperature": [27.0] * 120,
            "wind_speed": [0.0] * 120,
            "wind_direction": [0.0] * 120,
            "humidity": [82.0] * 120,
            "pressure": [758.0] * 120,
            "rainfall": [0.0] * 120,
            "solar_radiation": srad,
        })
        units = {
            "temperature": "c",
            "wind_speed": "m/s",
            "pressure": "mm hg",
            "rainfall": "mm",
        }
        station_meta = {
            "site_id": "99999",
            "latitude": "13.100N",
            "longitude": "80.200E",
            "anemometer_height_m": 10.0,
            "surface_roughness_m": 0.15,
            "bowen_ratio": 0.50,
            "albedo": 0.15,
        }
        with tempfile.TemporaryDirectory() as tmp:
            sfc_path = Path(tmp) / "epa24.sfc"
            generate_sfc_file(
                df,
                sfc_path,
                units=units,
                station_meta=station_meta,
                aggregate_hourly=True,
                epa_format=True,
            )
            lines = sfc_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 25)  # 1 header + 24 hourly records
            self.assertIn("VERSION: 26135", lines[0])

            data_lines = lines[1:]
            self.assertEqual([int(ln.split()[4]) for ln in data_lines], list(range(1, 25)))
            for idx, ln in enumerate(data_lines, start=1):
                self.assertEqual(len(ln), 175, f"Hour {idx} expected 175 chars, got {len(ln)}")
                toks = ln.split()
                if idx <= 6:
                    self.assertEqual(toks[14], "1.00", f"Hour {idx} nighttime albedo should be 1.00")
                    self.assertEqual(toks[20], "0", f"Hour {idx} measured zero rain ipcode should be 0")
                elif idx <= 10:
                    self.assertEqual(toks[14], "-9.00", f"Hour {idx} uncomputed daytime albedo should be -9.00")
                    self.assertEqual(toks[20], "0", f"Hour {idx} measured zero rain ipcode should be 0")
                else:
                    self.assertEqual(toks[20], "9999", f"Hour {idx} unmeasured ipcode should be 9999")


if __name__ == "__main__":
    unittest.main()
