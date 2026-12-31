"""Runner that executes SFC & PFL comparisons and writes JSON, CSV, and HTML reports."""

from __future__ import annotations

import csv
import html
import json
from pathlib import Path
from typing import Any

from comparison_engine.aermap_comparator import compare_aermap
from comparison_engine.aermod_comparator import compare_aermod
from comparison_engine.pfl_comparator import compare_pfl
from comparison_engine.plc_comparator import compare_plc, validate_plc_standalone
from comparison_engine.sfc_comparator import compare_sfc
from utils.file_reader import load_json_file


def _write_csv_summary(results: list[dict[str, Any]], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "file_type",
            "expected_file",
            "actual_file",
            "passed",
            "expected_rows",
            "actual_rows",
            "expected_valid",
            "actual_valid",
            "structural_passed",
            "numeric_passed",
        ])
        for res in results:
            writer.writerow([
                res["file_type"],
                Path(res["expected_file"]).name,
                Path(res["actual_file"]).name,
                res["passed"],
                res["structural"]["expected_rows"],
                res["structural"]["actual_rows"],
                res["expected_validation"]["is_valid"],
                res["actual_validation"]["is_valid"],
                res["structural"]["passed"],
                res["numeric"]["passed"],
            ])


def _write_html_report(results: list[dict[str, Any]], html_path: Path) -> None:
    rows_html = []
    for res in results:
        status_color = "#1b7f3b" if res["passed"] else "#b42318"
        status_label = "PASS" if res["passed"] else "FAIL"
        rows_html.append(
            f"<tr>"
            f"<td>{html.escape(res['file_type'])}</td>"
            f"<td>{html.escape(Path(res['expected_file']).name)}</td>"
            f"<td>{html.escape(Path(res['actual_file']).name)}</td>"
            f"<td>{res['structural']['expected_rows']}</td>"
            f"<td>{res['structural']['actual_rows']}</td>"
            f"<td style='color:{status_color};font-weight:bold'>{status_label}</td>"
            f"</tr>"
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>AERMOD Output Verification Report</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 2rem; color: #1f2937; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 1rem; }}
    th, td {{ border: 1px solid #d1d5db; padding: 0.6rem 0.8rem; text-align: left; }}
    th {{ background: #1f4e78; color: #ffffff; }}
  </style>
</head>
<body>
  <h1>AERMOD Output Verification Report</h1>
  <table>
    <thead>
      <tr>
        <th>Type</th>
        <th>Expected File</th>
        <th>Actual File</th>
        <th>Expected Rows</th>
        <th>Actual Rows</th>
        <th>Status</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
</body>
</html>
"""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(doc, encoding="utf-8")


def run_verification(
    verifier_root: Path,
    exp_sfc: Path | None = None,
    act_sfc: Path | None = None,
    exp_pfl: Path | None = None,
    act_pfl: Path | None = None,
    exp_plc: Path | None = None,
    act_plc: Path | None = None,
    exp_aermap: Path | None = None,
    act_aermap: Path | None = None,
    exp_aermod: Path | None = None,
    act_aermod: Path | None = None,
    allow_default_expected: bool = True,
) -> dict[str, Any]:
    """Compare expected vs. actual SFC/PFL/PLC/AERMAP/AERMOD files and write JSON, CSV, and HTML reports."""
    schemas_dir = verifier_root / "schemas"
    sfc_schema = load_json_file(schemas_dir / "sfc_schema.json")
    pfl_schema = load_json_file(schemas_dir / "pfl_schema.json")
    plc_schema_path = schemas_dir / "plc_schema.json"
    plc_schema = load_json_file(plc_schema_path) if plc_schema_path.exists() else pfl_schema
    rules = load_json_file(schemas_dir / "comparison_rules.json")

    if allow_default_expected:
        exp_sfc = exp_sfc or (verifier_root / "expected_output" / "sfc" / "reference.sfc")
        act_sfc = act_sfc or (verifier_root / "actual_output" / "sfc" / "generated.sfc")
        # Only compare PFL when both expected and actual PFL paths are explicitly available (never compare PLC as PFL)
        exp_plc = exp_plc or (verifier_root / "expected_output" / "plc" / "reference.plc")
        act_plc = act_plc or (verifier_root / "actual_output" / "plc" / "generated.plc")
        exp_aermap = exp_aermap or (verifier_root / "expected_output" / "aermap" / "reference.rou")
        act_aermap = act_aermap or (verifier_root / "actual_output" / "aermap" / "generated.rou")
        exp_aermod = exp_aermod or (verifier_root / "expected_output" / "aermod" / "reference.plt")
        act_aermod = act_aermod or (verifier_root / "actual_output" / "aermod" / "generated.plt")

    results: list[dict[str, Any]] = []
    if exp_sfc and act_sfc and exp_sfc.exists() and act_sfc.exists():
        results.append(compare_sfc(exp_sfc, act_sfc, sfc_schema, rules))
    if exp_pfl and act_pfl and exp_pfl.exists() and act_pfl.exists():
        results.append(compare_pfl(exp_pfl, act_pfl, pfl_schema, rules))
    if exp_plc and act_plc and exp_plc.exists() and act_plc.exists():
        results.append(compare_plc(exp_plc, act_plc, plc_schema, rules))
    elif act_plc and act_plc.exists():
        results.append(validate_plc_standalone(act_plc, plc_schema))
    if exp_aermap and act_aermap and exp_aermap.exists() and act_aermap.exists():
        results.append(compare_aermap(exp_aermap, act_aermap))
    if exp_aermod and act_aermod and exp_aermod.exists() and act_aermod.exists():
        results.append(compare_aermod(exp_aermod, act_aermod))

    reports_dir = verifier_root / "comparison_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    detailed_path = reports_dir / "detailed_report.json"
    summary_csv_path = reports_dir / "comparison_summary.csv"
    html_report_path = reports_dir / "comparison_report.html"

    if not results:
        status = "NOT VERIFIED"
        overall_passed = False
    elif all(r["passed"] for r in results):
        status = "PASS"
        overall_passed = True
    elif any(r["passed"] for r in results):
        status = "PARTIAL PASS"
        overall_passed = False
    else:
        status = "FAIL"
        overall_passed = False

    summary_payload = {
        "status": status,
        "overall_passed": overall_passed,
        "comparisons": results,
    }
    detailed_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    _write_csv_summary(results, summary_csv_path)
    _write_html_report(results, html_report_path)

    return summary_payload
