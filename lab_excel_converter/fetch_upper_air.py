from pathlib import Path
import io
import zipfile
import requests

def fetch_upper_air(station_id="INM00043346", year=2026):
    output_dir = Path("upper_air_data")
    output_dir.mkdir(parents=True, exist_ok=True)

    url = (
        "https://www.ncei.noaa.gov/pub/data/igra/"
        f"data/data-y2d/{station_id}-data-beg{year}.txt.zip"
    )

    print(f"Fetching NOAA IGRA data: {station_id}, {year}")

    response = requests.get(
        url,
        timeout=(15, 120),
        headers={"User-Agent": "SMSLA-Weather-Converter/1.0"}
    )
    response.raise_for_status()

    archive = io.BytesIO(response.content)

    if not zipfile.is_zipfile(archive):
        raise ValueError("The NOAA response is not a valid ZIP file.")

    with zipfile.ZipFile(archive) as zf:
        for item in zf.infolist():
            target = (output_dir / item.filename).resolve()

            # Prevent archive entries from writing outside the output folder.
            if not target.is_relative_to(output_dir.resolve()):
                raise ValueError("Unsafe path in downloaded archive.")

            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(item))

    print(f"Download successful. Files saved in: {output_dir.resolve()}")
    return output_dir


if __name__ == "__main__":
    fetch_upper_air()