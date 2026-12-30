"""Week 3 validator for Member A (SIH PS 26192).

Checks all Week 3 deliverables:
  1. Verified historical event spreadsheet (data/processed/historical_events.csv)
  2. Terrain slope diagnostic raster (data/raw/chamoli_slope_deg.tif)
  3. Per-village susceptibility scores (data/processed/village_susceptibility.csv
     and data/processed/village_susceptibility.json)

Usage:
    python src/validate_week3.py
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
EVENTS_CSV = ROOT / "data" / "processed" / "historical_events.csv"
SLOPE_TIF = ROOT / "data" / "raw" / "chamoli_slope_deg.tif"
SUSC_CSV = ROOT / "data" / "processed" / "village_susceptibility.csv"
SUSC_JSON = ROOT / "data" / "processed" / "village_susceptibility.json"

REQUIRED_EVENT_COLS = {
    "event_id",
    "date",
    "year",
    "event_type",
    "trigger",
    "severity",
    "severity_weight",
    "nearest_village_id",
    "location_name",
    "latitude",
    "longitude",
    "river_valley",
    "rain_event_label",
    "impact_summary",
    "source_name",
    "source_url",
}
VALID_SEVERITIES = {"moderate", "major", "catastrophic"}
VALID_TIERS = {"Low", "Moderate", "High", "Very High"}
CHAMOLI_BOUNDS = {"lat_min": 29.9, "lat_max": 31.1, "lon_min": 79.0, "lon_max": 80.1}


def expected_tier(score: float) -> str:
    if score >= 75.0:
        return "Very High"
    if score >= 55.0:
        return "High"
    if score >= 35.0:
        return "Moderate"
    return "Low"


def check_events(expected_ids: set[str]) -> list[str]:
    errors: list[str] = []
    if not EVENTS_CSV.exists():
        return [f"Missing {EVENTS_CSV}"]

    df = pd.read_csv(EVENTS_CSV)
    missing = REQUIRED_EVENT_COLS - set(df.columns)
    if missing:
        return [f"historical_events.csv missing columns: {sorted(missing)}"]

    if len(df) < 12:
        errors.append(f"Expected >=12 verified historical events, got {len(df)}.")
    if df["event_id"].duplicated().any():
        errors.append("Duplicate event_id found in historical_events.csv.")

    for idx, row in df.iterrows():
        eid = row["event_id"]
        try:
            dt = datetime.strptime(str(row["date"]), "%Y-%m-%d")
            if dt.year != int(row["year"]):
                errors.append(f"{eid}: year mismatch with date {row['date']}")
        except ValueError:
            errors.append(f"{eid}: invalid date '{row['date']}'")

        if row["severity"] not in VALID_SEVERITIES:
            errors.append(f"{eid}: invalid severity '{row['severity']}'")
        if str(row["nearest_village_id"]) not in expected_ids:
            errors.append(f"{eid}: unknown nearest_village_id '{row['nearest_village_id']}'")
        if not (CHAMOLI_BOUNDS["lat_min"] <= float(row["latitude"]) <= CHAMOLI_BOUNDS["lat_max"]):
            errors.append(f"{eid}: latitude out of Chamoli bounds")
        if not (CHAMOLI_BOUNDS["lon_min"] <= float(row["longitude"]) <= CHAMOLI_BOUNDS["lon_max"]):
            errors.append(f"{eid}: longitude out of Chamoli bounds")
        if not str(row["source_url"]).startswith("https://"):
            errors.append(f"{eid}: source_url must be https://")
        if int(row["rain_event_label"]) not in (0, 1):
            errors.append(f"{eid}: rain_event_label must be 0 or 1")

    if not errors:
        rain_cnt = int((df["rain_event_label"] == 1).sum())
        print(
            f"  [OK] historical_events.csv: {len(df)} events "
            f"({df['year'].min()}-{df['year'].max()}, {rain_cnt} rain-triggered, "
            f"{len(df) - rain_cnt} non-rain hazard)"
        )
    return errors


def check_slope_raster() -> list[str]:
    errors: list[str] = []
    if not SLOPE_TIF.exists():
        return [f"Missing {SLOPE_TIF}"]

    with rasterio.open(SLOPE_TIF) as src:
        if str(src.crs) != "EPSG:4326":
            errors.append(f"Unexpected slope raster CRS: {src.crs}")
        arr = src.read(1)
        valid = arr[arr != src.nodata] if src.nodata is not None else arr.ravel()
        if valid.size == 0:
            errors.append("Slope raster has no valid pixels.")
        else:
            smin, smax, smean = float(valid.min()), float(valid.max()), float(valid.mean())
            if smin < 0.0 or smax > 90.0:
                errors.append(f"Slope degrees out of range: {smin:.1f}..{smax:.1f}")
            print(
                f"  [OK] chamoli_slope_deg.tif: {src.width}x{src.height} px, "
                f"mean={smean:.1f}°, max={smax:.1f}°"
            )
    return errors


def check_susceptibility(expected_ids: set[str]) -> list[str]:
    errors: list[str] = []
    if not SUSC_CSV.exists():
        errors.append(f"Missing {SUSC_CSV}")
    else:
        df = pd.read_csv(SUSC_CSV)
        ids = set(df["id"].astype(str))
        if ids != expected_ids:
            errors.append(f"village_susceptibility.csv ID mismatch: {sorted(expected_ids ^ ids)}")

        score_cols = ["slope_score", "stream_score", "event_score", "susceptibility_score"]
        for col in score_cols:
            vals = df[col].astype(float)
            if vals.isna().any() or not np.all((vals >= 0.0) & (vals <= 100.0)):
                errors.append(f"Column '{col}' contains null or out-of-range (0-100) values.")

        for _, row in df.iterrows():
            tier = str(row["susceptibility_tier"])
            if tier not in VALID_TIERS:
                errors.append(f"{row['id']}: invalid tier '{tier}'")
            elif tier != expected_tier(float(row["susceptibility_score"])):
                errors.append(f"{row['id']}: tier '{tier}' mismatches score {row['susceptibility_score']}")

        # Physical sanity check: ridge town Auli should be further from major river than confluence town Vishnuprayag
        by_name = df.set_index("name")
        if "Vishnuprayag" in by_name.index and "Auli" in by_name.index:
            d_vp = float(by_name.loc["Vishnuprayag", "dist_to_major_river_m"])
            d_auli = float(by_name.loc["Auli", "dist_to_major_river_m"])
            if d_vp >= d_auli:
                errors.append(
                    f"Physical sanity check failed: Vishnuprayag ({d_vp} m) should be closer to major river than Auli ({d_auli} m)."
                )

        if not errors:
            tiers = df["susceptibility_tier"].value_counts().to_dict()
            print(
                f"  [OK] village_susceptibility.csv: {len(df)} villages, "
                f"score={df['susceptibility_score'].min():.1f}..{df['susceptibility_score'].max():.1f}, "
                f"tiers={tiers}"
            )

    if not SUSC_JSON.exists():
        errors.append(f"Missing {SUSC_JSON}")
    else:
        payload = json.loads(SUSC_JSON.read_text(encoding="utf-8"))
        if payload.get("village_count") != len(expected_ids):
            errors.append(f"village_susceptibility.json count mismatch: {payload.get('village_count')}")
        if len(payload.get("villages", [])) != len(expected_ids):
            errors.append("village_susceptibility.json villages array length mismatch.")
        else:
            print(f"  [OK] village_susceptibility.json: {len(payload['villages'])} villages ready for backend/DB")

    return errors


def main() -> int:
    with VILLAGES_CSV.open("r", encoding="utf-8", newline="") as f:
        expected_ids = {row["id"].strip() for row in csv.DictReader(f)}

    print(f"Validating Week 3 deliverables for {len(expected_ids)} Chamoli villages...")
    errors: list[str] = []

    print("\n1. Historical flood & landslide spreadsheet:")
    errors.extend(check_events(expected_ids))

    print("\n2. Terrain slope raster:")
    errors.extend(check_slope_raster())

    print("\n3. Per-village susceptibility scores:")
    errors.extend(check_susceptibility(expected_ids))

    if errors:
        print("\nWeek 3 validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("\nWeek 3 validation PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
