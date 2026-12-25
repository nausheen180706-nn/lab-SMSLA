# Adding New Weather Station Datasets

This guide explains how to onboard a new weather station `.xlsx`, `.xls`, or `.csv` report into **Lab SMSLA**.

## 1. Place the Sample File

Copy the new report into:
```text
lab_excel_converter/input_test/
```
The original file is never modified during processing.

## 2. Check Column Headings & Aliases

1. Inspect the column headers in your file (e.g., `Ambient Temp (degC)`, `WS_Avg (km/h)`).
2. `lab_excel_converter/converter/excel_parser.py` automatically detects banner rows, unit rows, and units in parentheses/after dashes (e.g. `Temp (°C)`, `Barometer - mm Hg`).
3. If your station uses new column names not yet in `lab_excel_converter/aliases.json`, add them under the appropriate canonical field (`timestamp`, `temperature`, `humidity`, `pressure`, `wind_speed`, `wind_direction`, `rainfall`, `solar_radiation`, `height`, etc.).

## 3. Configure AERMET / AERMAP Metadata (Optional)

Edit `lab_excel_converter/config/pipeline_config.json`:
- `aermet.default_station`: set `site_id`, `latitude`, `longitude`, `time_adjust`, `anemometer_height_m`, `albedo`, `bowen_ratio`, `surface_roughness_m`.
- For full AERMET Stage 2 `.sfc` / `.pfl` reference generation, supply an upper-air sounding file (`UPPERAIR` pathway) when calling `run_environmental_pipeline(..., upperair_file=...)`.
- For AERMAP terrain processing, supply an `AermapTerrainConfig` with DEM or GeoTIFF NED terrain files and receptor/source coordinates.

## 4. Run the Pipeline & Verify Outputs

Run via PowerShell:
```powershell
.\.venv\Scripts\python.exe lab_excel_converter\main.py --input lab_excel_converter\input_test\<your_file>.csv --mode both --pipeline
```

Or launch the web dashboard:
```powershell
.\.venv\Scripts\python.exe lab_excel_converter\main.py --dashboard
```
Then open `http://127.0.0.1:8501` in your browser to upload files, inspect verification tables, and download generated `.sfc`, `.plc`, and JSON/CSV/HTML reports.
