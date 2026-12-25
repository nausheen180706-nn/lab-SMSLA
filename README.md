# Lab SMSLA — Environmental Report Converter & Verifier

## Project Structure

- `AERMET/` — AERMET executable (`executable/aermet.exe`, version `26135`), user guide, test cases, and working directory.
- `AERMAP/` — AERMAP executable (`executable/aermap.exe`, version `24142`), NADCON `.las`/`.los` grids, user guide, test cases, and working directory.
- `lab_excel_converter/` — Modular converter, ML anomaly detector, central `environmental_pipeline.py` orchestrator, and web dashboard (`dashboard.py`).
- `verifier/` — Independent verification engine comparing `expected_output/` against `actual_output/` for `sfc/`, `pfl/`, `plc/`, and `aermap/`.
- `logs/` — Pipeline, AERMET (`logs/aermet/`), and AERMAP (`logs/aermap/`) execution logs.
- `docs/` — Documentation, including [ADDING_WEATHER_STATIONS.md](docs/ADDING_WEATHER_STATIONS.md).
- `.venv/` — Python virtual environment.

## PowerShell Quick Start

Run the existing converter CLI:
```powershell
.\.venv\Scripts\python.exe lab_excel_converter\main.py --input lab_excel_converter\input_test\SMSLA_WEATHER_STATION_12-3-26_12-00_AM_3_Month_1796272798_v2.csv --mode both --pipeline
```

Launch the web dashboard:
```powershell
.\.venv\Scripts\python.exe lab_excel_converter\main.py --dashboard
```

Run the independent verifier directly:
```powershell
.\.venv\Scripts\python.exe verifier\main.py
```

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s lab_excel_converter\tests -v
```
