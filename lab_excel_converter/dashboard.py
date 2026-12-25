"""Web dashboard for Lab SMSLA Environmental Report Conversion & Verification System."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from converter.config_loader import PipelineConfig, load_pipeline_config
from converter.environmental_pipeline import PipelineRunResult, run_environmental_pipeline
from converter.excel_parser import SUPPORTED_INPUT_EXTENSIONS

_STATE: dict[str, Any] = {"last_run": None, "config": None}


def _status_badge(status: str) -> str:
    colors = {
        "PASS": "#15803d",
        "SUCCESS": "#15803d",
        "PARTIAL PASS": "#b45309",
        "FAIL": "#b91c1c",
        "FAILED": "#b91c1c",
        "INSUFFICIENT_DATA": "#b45309",
        "NOT VERIFIED": "#4b5563",
        "SKIPPED": "#4b5563",
        "BLOCKED": "#b91c1c",
    }
    bg = colors.get(status.upper(), "#374151")
    return f"<span style='background:{bg};color:#fff;padding:3px 8px;border-radius:4px;font-weight:600;font-size:0.85em'>{html.escape(status)}</span>"


def render_dashboard_html(config: PipelineConfig, last_run: PipelineRunResult | None = None) -> str:
    input_dir = config.workspace_root / "lab_excel_converter" / "input_test"
    sample_files = (
        sorted(p.name for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_INPUT_EXTENSIONS)
        if input_dir.exists()
        else []
    )
    options_html = "".join(
        f"<option value='{html.escape(name)}'>{html.escape(name)}</option>"
        for name in sample_files
    )

    run_section = "<p>No run executed yet. Select a file from <code>input_test/</code> or upload an Excel/CSV report.</p>"
    if last_run is not None:
        aermet_st = last_run.aermet_result.status if last_run.aermet_result else "NOT_RUN"
        aermap_st = last_run.aermap_result.status if last_run.aermap_result else "NOT_RUN"
        aermod_st = last_run.aermod_result.status if last_run.aermod_result else "NOT_RUN"
        sfc_st = "GENERATED" if last_run.generated_sfc and last_run.generated_sfc.exists() else "NOT_GENERATED"
        pfl_st = (
            "GENERATED"
            if last_run.aermet_result and last_run.aermet_result.pfl_valid
            else "NOT_GENERATED (insufficient upper-air/PFL data)"
        )
        plc_st = "GENERATED" if last_run.generated_plc and last_run.generated_plc.exists() else "NOT_GENERATED"

        downloads: list[str] = []
        if last_run.generated_sfc and last_run.generated_sfc.exists():
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.generated_sfc))}'>Generated SFC</a>")
        if last_run.aermet_result and last_run.aermet_result.pfl_valid and last_run.aermet_result.pfl_path:
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.aermet_result.pfl_path))}'>Generated PFL</a>")
        if last_run.generated_plc and last_run.generated_plc.exists():
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.generated_plc))}'>Generated PLC</a>")
        if last_run.aermap_result and last_run.aermap_result.receptor_out_path and last_run.aermap_result.receptor_out_path.exists():
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.aermap_result.receptor_out_path))}'>AERMAP Receptors</a>")
        if last_run.generated_aermod and last_run.generated_aermod.exists():
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.generated_aermod))}'>AERMOD Plot</a>")
        if last_run.aermod_result and last_run.aermod_result.out_path and last_run.aermod_result.out_path.exists():
            downloads.append(f"<a href='/download?path={urllib.parse.quote(str(last_run.aermod_result.out_path))}'>AERMOD Out</a>")
        for label, rpath in last_run.report_paths.items():
            if Path(rpath).exists():
                downloads.append(f"<a href='/download?path={urllib.parse.quote(rpath)}'>Report ({label.upper()})</a>")

        comp_rows = ""
        for comp in last_run.verification_report.get("comparisons", []):
            st = "PASS" if comp.get("passed") else "FAIL"
            comp_rows += (
                f"<tr><td>{html.escape(comp.get('file_type', ''))}</td>"
                f"<td>{html.escape(Path(comp.get('expected_file', '')).name)}</td>"
                f"<td>{html.escape(Path(comp.get('actual_file', '')).name)}</td>"
                f"<td>{comp.get('structural', {}).get('expected_rows', 0)}</td>"
                f"<td>{comp.get('structural', {}).get('actual_rows', 0)}</td>"
                f"<td>{_status_badge(st)}</td></tr>"
            )
        if not comp_rows:
            comp_rows = "<tr><td colspan='6'>No expected vs. actual comparison pairs available (status: NOT VERIFIED).</td></tr>"

        log_text = ""
        if last_run.log_path and last_run.log_path.exists():
            log_text = last_run.log_path.read_text(encoding="utf-8", errors="ignore")
        if last_run.aermet_result and last_run.aermet_result.missing_requirements:
            log_text += "\n\nAERMET Missing Requirements:\n- " + "\n- ".join(last_run.aermet_result.missing_requirements)
        if last_run.aermap_result and last_run.aermap_result.missing_requirements:
            log_text += "\n\nAERMAP Missing Requirements:\n- " + "\n- ".join(last_run.aermap_result.missing_requirements)
        if last_run.aermod_result and last_run.aermod_result.missing_requirements:
            log_text += "\n\nAERMOD Missing Requirements:\n- " + "\n- ".join(last_run.aermod_result.missing_requirements)

        preview_html = ""
        sample_rows = last_run.input_preview.get("sample_rows", [])
        if sample_rows:
            cols = list(sample_rows[0].keys())[:10]
            p_head = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
            p_body = "".join(
                "<tr>" + "".join(f"<td>{html.escape(str(r.get(c, '')))}</td>" for c in cols) + "</tr>"
                for r in sample_rows
            )
            preview_html = f"<h3>Input Data Preview (First {len(sample_rows)} rows)</h3><table><thead><tr>{p_head}</tr></thead><tbody>{p_body}</tbody></table>"

        run_section = f"""
        <h2>Latest Pipeline Run: {html.escape(last_run.input_file.name)} <small>(Job: {html.escape(last_run.job_id)})</small></h2>
        <div class='grid'>
          <div class='card'><b>Verification Status</b><br/>{_status_badge(last_run.status)}</div>
          <div class='card'><b>Observations</b><br/>{last_run.observation_count}</div>
          <div class='card'><b>Missing Values</b><br/>{last_run.anomaly_report.missing_value_count}</div>
          <div class='card'><b>Anomalies</b><br/>{last_run.anomaly_report.anomaly_count}</div>
          <div class='card'><b>AERMET Status</b><br/>{_status_badge(aermet_st)}</div>
          <div class='card'><b>AERMAP Status</b><br/>{_status_badge(aermap_st)}</div>
          <div class='card'><b>AERMOD Status</b><br/>{_status_badge(aermod_st)}</div>
          <div class='card'><b>Processing Time</b><br/>{last_run.processing_time_sec:.3f}s</div>
        </div>
        <p><b>Detected Parameters:</b> {html.escape(', '.join(last_run.detected_parameters))}</p>
        <p><b>Output Generation:</b> SFC={html.escape(sfc_st)} | PFL={html.escape(pfl_st)} | PLC={html.escape(plc_st)}</p>
        <p><b>Downloads:</b> {' | '.join(downloads) if downloads else 'None'}</p>
        {preview_html}
        <h3>Expected vs. Actual Comparison</h3>
        <table>
          <thead><tr><th>Type</th><th>Expected</th><th>Actual</th><th>Expected Rows</th><th>Actual Rows</th><th>Status</th></tr></thead>
          <tbody>{comp_rows}</tbody>
        </table>
        <h3>Execution Logs</h3>
        <pre>{html.escape(log_text)}</pre>
        """

    return f"""<!DOCTYPE html>
<html lang='en'>
<head>
  <meta charset='utf-8'/>
  <title>Lab SMSLA Environmental Converter & Verifier</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 2rem; background:#f8fafc; color:#0f172a; }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin:1rem 0; }}
    .card {{ background:#fff; border:1px solid #e2e8f0; border-radius:6px; padding:12px; }}
    table {{ border-collapse:collapse; width:100%; background:#fff; margin:1rem 0; }}
    th, td {{ border:1px solid #cbd5e1; padding:8px; text-align:left; }}
    th {{ background:#1e3a5f; color:#fff; }}
    pre {{ background:#0f172a; color:#e2e8f0; padding:12px; border-radius:6px; overflow-x:auto; }}
    form {{ background:#fff; padding:16px; border:1px solid #e2e8f0; border-radius:6px; margin-bottom:1.5rem; }}
  </style>
</head>
<body>
  <h1>Lab SMSLA — Environmental Report Converter &amp; Verifier</h1>
  <form method='POST' action='/run' enctype='multipart/form-data'>
    <label>Excel/CSV File Path:
      <input type='text' name='file_path' placeholder='C:\\Users\\DINESH\\Downloads\\weather_station_report.xlsx' style='width:340px'/>
    </label>
    &nbsp;or Select in <code>input_test/</code>:
    <select name='sample_file'>{options_html}</select>
    &nbsp;or Upload (.xlsx/.xls/.csv): <input type='file' name='upload_file' accept='.xlsx,.xls,.csv'/>
    &nbsp;<button type='submit'>Run Pipeline</button>
  </form>
  {run_section}
</body>
</html>"""


def _parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[str | None, bytes]]:
    m = re.search(r"boundary=([^\s;]+)", content_type)
    if not m:
        return {}
    boundary = m.group(1).strip('"').encode("ascii")
    parts: dict[str, tuple[str | None, bytes]] = {}
    for chunk in body.split(b"--" + boundary)[1:]:
        if chunk.startswith(b"--") or b"\r\n\r\n" not in chunk:
            continue
        header_raw, payload = chunk.split(b"\r\n\r\n", 1)
        payload = payload.rstrip(b"\r\n")
        header_text = header_raw.decode("utf-8", errors="ignore")
        name_m = re.search(r'name="([^"]+)"', header_text)
        if not name_m:
            continue
        fn_m = re.search(r'filename="([^"]*)"', header_text)
        parts[name_m.group(1)] = (fn_m.group(1) if fn_m else None, payload)
    return parts


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        cfg: PipelineConfig = _STATE["config"]
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/download":
            qs = urllib.parse.parse_qs(parsed.query)
            raw_path = qs.get("path", [""])[0]
            target = Path(raw_path).resolve()
            # Restrict downloads to workspace_root
            if str(target).startswith(str(cfg.workspace_root.resolve())) and target.exists() and target.is_file():
                data = target.read_bytes()
                self.send_response(200)
                self.send_header("Content-Disposition", f'attachment; filename="{target.name}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404, "File not found")
            return

        page = render_dashboard_html(cfg, _STATE.get("last_run")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self) -> None:  # noqa: N802
        cfg: PipelineConfig = _STATE["config"]
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        ctype = self.headers.get("Content-Type", "")
        parts = _parse_multipart(ctype, body)

        target_input: Path | None = None
        if "file_path" in parts:
            raw_fp = parts["file_path"][1].decode("utf-8", errors="ignore").strip().strip('"')
            if raw_fp:
                candidate = Path(raw_fp)
                if not candidate.exists() or not candidate.is_file():
                    err_html = f"<h1>Invalid File Path</h1><pre>File not found: {html.escape(raw_fp)}</pre><a href='/'>Back</a>".encode("utf-8")
                    self.send_response(400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(err_html)
                    return
                target_input = candidate
        if target_input is None and "upload_file" in parts and parts["upload_file"][0] and parts["upload_file"][1]:
            fname, data = parts["upload_file"]
            uploads_dir = cfg.workspace_root / "lab_excel_converter" / "input_test"
            uploads_dir.mkdir(parents=True, exist_ok=True)
            target_input = uploads_dir / Path(fname).name
            target_input.write_bytes(data)
        elif target_input is None and "sample_file" in parts:
            sample_name = parts["sample_file"][1].decode("utf-8", errors="ignore").strip()
            if sample_name:
                target_input = cfg.workspace_root / "lab_excel_converter" / "input_test" / sample_name

        if target_input and target_input.exists():
            try:
                _STATE["last_run"] = run_environmental_pipeline(target_input, config=cfg)
            except Exception as exc:
                err_html = f"<h1>Pipeline Error</h1><pre>{html.escape(str(exc))}</pre><a href='/'>Back</a>".encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(err_html)
                return

        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


def serve_dashboard(host: str = "127.0.0.1", port: int = 8501, config: PipelineConfig | None = None) -> None:
    """Start the local Lab SMSLA web dashboard."""
    cfg = config or load_pipeline_config()
    _STATE["config"] = cfg
    server = ThreadingHTTPServer((host, port), DashboardHandler)
    print(f"Lab SMSLA Dashboard running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    serve_dashboard()
