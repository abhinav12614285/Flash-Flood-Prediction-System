"""Week 2 validator for Member A (SIH PS 26192).

Checks all Week 2 deliverables:
  1. Open-Meteo latest hourly dataset (data/raw/openmeteo_latest_raw.json,
     data/processed/weather_hourly.csv, data/processed/weather_summary_latest.csv)
  2. Offline heavy-rain replay datasets (data/replay/*.csv & replay_manifest.json)
  3. SRTM 30 m DEM GeoTIFF & metadata (data/raw/chamoli_dem_30m.tif,
     data/raw/dem_metadata.json, data/processed/village_elevations.csv)

Usage:
    python src/validate_week2.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
RAW_WEATHER_JSON = ROOT / "data" / "raw" / "openmeteo_latest_raw.json"
WEATHER_HOURLY_CSV = ROOT / "data" / "processed" / "weather_hourly.csv"
WEATHER_SUMMARY_CSV = ROOT / "data" / "processed" / "weather_summary_latest.csv"
REPLAY_DIR = ROOT / "data" / "replay"
REPLAY_MANIFEST = REPLAY_DIR / "replay_manifest.json"
DEM_TIF = ROOT / "data" / "raw" / "chamoli_dem_30m.tif"
DEM_META_JSON = ROOT / "data" / "raw" / "dem_metadata.json"
VILLAGE_ELEV_CSV = ROOT / "data" / "processed" / "village_elevations.csv"

REQUIRED_WEATHER_COLS = {
    "village_id",
    "village_name",
    "latitude",
    "longitude",
    "time_utc",
    "precipitation_mm",
    "rain_mm",
    "soil_moisture_0_7cm",
    "soil_moisture_7_28cm",
    "temperature_2m_c",
    "relative_humidity_2m_pct",
    "data_source",
    "is_weather_model",
}


def load_expected_ids() -> set[str]:
    with VILLAGES_CSV.open("r", encoding="utf-8", newline="") as f:
        return {row["id"].strip() for row in csv.DictReader(f)}


def check_weather(expected_ids: set[str]) -> list[str]:
    errors: list[str] = []
    if not RAW_WEATHER_JSON.exists():
        errors.append(f"Missing {RAW_WEATHER_JSON}")
    else:
        raw = json.loads(RAW_WEATHER_JSON.read_text(encoding="utf-8"))
        if raw.get("village_count") != len(expected_ids):
            errors.append(f"Raw weather village_count mismatch: {raw.get('village_count')}")
        if not raw.get("attribution"):
            errors.append("Raw weather JSON missing attribution field.")

    if not WEATHER_HOURLY_CSV.exists():
        errors.append(f"Missing {WEATHER_HOURLY_CSV}")
    else:
        df = pd.read_csv(WEATHER_HOURLY_CSV)
        missing_cols = REQUIRED_WEATHER_COLS - set(df.columns)
        if missing_cols:
            errors.append(f"weather_hourly.csv missing columns: {sorted(missing_cols)}")
        else:
            ids = set(df["village_id"].astype(str))
            if ids != expected_ids:
                errors.append(f"weather_hourly.csv IDs mismatch: diff={sorted(expected_ids ^ ids)}")
            if len(df) < len(expected_ids) * 168:
                errors.append(f"weather_hourly.csv has fewer than 7 days of hourly rows ({len(df)}).")
            if df["precipitation_mm"].isna().mean() > 0.05:
                errors.append("weather_hourly.csv has >5% null precipitation_mm.")
            if df["soil_moisture_0_7cm"].isna().mean() > 0.10:
                errors.append("weather_hourly.csv has >10% null soil_moisture_0_7cm.")
            if (df["precipitation_mm"].dropna() < 0).any():
                errors.append("weather_hourly.csv contains negative precipitation values.")
            print(
                f"  [OK] weather_hourly.csv: {len(df)} rows, {len(ids)} villages, "
                f"{df['time_utc'].min()} .. {df['time_utc'].max()}"
            )

    if not WEATHER_SUMMARY_CSV.exists():
        errors.append(f"Missing {WEATHER_SUMMARY_CSV}")
    else:
        sdf = pd.read_csv(WEATHER_SUMMARY_CSV)
        if set(sdf["village_id"].astype(str)) != expected_ids:
            errors.append("weather_summary_latest.csv village IDs do not match villages.csv")
        else:
            print(f"  [OK] weather_summary_latest.csv: {len(sdf)} villages")

    return errors


def check_replay(expected_ids: set[str]) -> list[str]:
    errors: list[str] = []
    if not REPLAY_MANIFEST.exists():
        return [f"Missing {REPLAY_MANIFEST}"]

    manifest = json.loads(REPLAY_MANIFEST.read_text(encoding="utf-8"))
    events = manifest.get("events", [])
    if not events:
        return ["replay_manifest.json contains no events."]

    for ev in events:
        fpath = REPLAY_DIR / ev["file"]
        if not fpath.exists():
            errors.append(f"Missing replay file: {fpath}")
            continue
        df = pd.read_csv(fpath)
        ids = set(df["village_id"].astype(str))
        if ids != expected_ids:
            errors.append(f"{fpath.name}: village IDs mismatch")
        peak_daily = float(ev.get("peak_daily_precip_mm", 0))
        if peak_daily < 50.0:
            errors.append(f"{fpath.name}: peak daily precip {peak_daily} mm is unexpectedly low for a heavy-rain replay.")
        if df["soil_moisture_0_7cm"].isna().mean() > 0.05:
            errors.append(f"{fpath.name}: >5% null soil_moisture_0_7cm.")
        print(
            f"  [OK] replay/{fpath.name}: {len(df)} rows, peak_daily={peak_daily} mm "
            f"on {ev['peak_daily_date_utc']} at {ev['peak_daily_village']}"
        )

    return errors


def check_elevation(expected_ids: set[str]) -> list[str]:
    errors: list[str] = []
    if not DEM_TIF.exists():
        errors.append(f"Missing {DEM_TIF}")
    else:
        with rasterio.open(DEM_TIF) as src:
            if src.crs is None or str(src.crs) != "EPSG:4326":
                errors.append(f"Unexpected DEM CRS: {src.crs}")
            data = src.read(1)
            nodata = src.nodata
            valid = data[data != nodata] if nodata is not None else data.ravel()
            if valid.size == 0:
                errors.append("DEM contains no valid pixels.")
            else:
                vmin, vmax = int(valid.min()), int(valid.max())
                void_pct = 100.0 * (data.size - valid.size) / data.size
                if not (200 <= vmin <= 1500):
                    errors.append(f"DEM min elevation {vmin} m looks unexpected for Chamoli/foothills.")
                if not (6500 <= vmax <= 8200):
                    errors.append(f"DEM max elevation {vmax} m looks unexpected for Chamoli (Nanda Devi = 7816 m).")
                res_deg = abs(src.res[0])
                if not (0.0002 <= res_deg <= 0.0004):
                    errors.append(f"DEM pixel resolution {res_deg} deg is not ~1 arc-second (30 m).")
                print(
                    f"  [OK] chamoli_dem_30m.tif: {src.width}x{src.height} px, {src.crs}, "
                    f"{vmin}..{vmax} m, void={void_pct:.3f}%"
                )

    if not DEM_META_JSON.exists():
        errors.append(f"Missing {DEM_META_JSON}")
    else:
        meta = json.loads(DEM_META_JSON.read_text(encoding="utf-8"))
        if not meta.get("tiles"):
            errors.append("dem_metadata.json missing tiles list.")

    if not VILLAGE_ELEV_CSV.exists():
        errors.append(f"Missing {VILLAGE_ELEV_CSV}")
    else:
        edf = pd.read_csv(VILLAGE_ELEV_CSV)
        ids = set(edf["id"].astype(str))
        if ids != expected_ids:
            errors.append("village_elevations.csv IDs do not match villages.csv")
        null_elev = int(edf["srtm_30m_elevation_m"].isna().sum())
        if null_elev > 0:
            errors.append(f"village_elevations.csv has {null_elev} missing SRTM elevations.")
        else:
            vals = edf["srtm_30m_elevation_m"].astype(float)
            if not (np.all(vals >= 400) and np.all(vals <= 5500)):
                errors.append(
                    f"village_elevations.csv out-of-range village elevation: {vals.min()}..{vals.max()} m"
                )
            print(
                f"  [OK] village_elevations.csv: {len(edf)} villages, "
                f"{vals.min():.0f}..{vals.max():.0f} m (0 missing)"
            )

    return errors


def main() -> int:
    expected_ids = load_expected_ids()
    print(f"Validating Week 2 deliverables for {len(expected_ids)} Chamoli villages...")

    errors: list[str] = []
    print("\n1. Open-Meteo latest rainfall & soil moisture:")
    errors.extend(check_weather(expected_ids))

    print("\n2. Offline historical heavy-rain replay datasets:")
    errors.extend(check_replay(expected_ids))

    print("\n3. SRTM 30 m elevation data:")
    errors.extend(check_elevation(expected_ids))

    if errors:
        print("\nWeek 2 validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("\nWeek 2 validation PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
