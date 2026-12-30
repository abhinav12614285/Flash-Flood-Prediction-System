"""Week 2: Download hourly rainfall & soil moisture data from Open-Meteo.

Fetches free weather-model data (no API key required; attribution required) for
all 44 Chamoli settlements in data/processed/villages.csv:
  1. Live/recent window (past 7 days + next 48h forecast) -> data/raw/ & data/processed/
  2. Real historical heavy-rain replay events (ERA5 archive) -> data/replay/

IMPORTANT LIMITATION (state openly in demos):
  Open-Meteo values come from gridded weather models / reanalysis (~9-25 km),
  NOT physical rain gauges inside each village.

Usage:
    python src/download_weather.py
    python src/download_weather.py --skip-replay
    python src/download_weather.py --only-replay
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
REPLAY_DIR = ROOT / "data" / "replay"

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = [
    "precipitation",
    "rain",
    "snowfall",
    "soil_moisture_0_to_7cm",
    "soil_moisture_7_to_28cm",
    "temperature_2m",
    "relative_humidity_2m",
]

COLUMN_RENAME = {
    "precipitation": "precipitation_mm",
    "rain": "rain_mm",
    "snowfall": "snowfall_cm",
    "soil_moisture_0_to_7cm": "soil_moisture_0_7cm",
    "soil_moisture_7_to_28cm": "soil_moisture_7_28cm",
    "temperature_2m": "temperature_2m_c",
    "relative_humidity_2m": "relative_humidity_2m_pct",
}

REPLAY_EVENTS = [
    {
        "slug": "chamoli_2021_10_extreme_rain",
        "title": "October 2021 Uttarakhand Extreme Rainfall Event",
        "start_date": "2021-10-13",
        "end_date": "2021-10-20",
        "peak_date_expected": "2021-10-18",
        "notes": "Includes 5 antecedent days before the extreme Oct 18, 2021 rain spike across Chamoli.",
    },
    {
        "slug": "chamoli_2023_08_monsoon",
        "title": "August 2023 Chamoli Heavy Monsoon Event",
        "start_date": "2023-08-07",
        "end_date": "2023-08-16",
        "peak_date_expected": "2023-08-13",
        "notes": "Includes 6 antecedent days before the Aug 12-13, 2023 heavy monsoon rainfall.",
    },
]

BATCH_SIZE = 22
ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0, free non-commercial use under 10,000 calls/day)"


def load_villages() -> list[dict[str, Any]]:
    with VILLAGES_CSV.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["latitude"] = float(r["latitude"])
        r["longitude"] = float(r["longitude"])
    return rows


def request_json_with_retry(url: str, params: dict[str, Any], retries: int = 4) -> Any:
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, timeout=45)
            if resp.status_code == 429 or resp.status_code >= 500:
                wait = 2 ** attempt
                print(f"  HTTP {resp.status_code}, retrying in {wait}s (attempt {attempt}/{retries})...")
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                wait = 2 ** attempt
                print(f"  Request error ({exc}), retrying in {wait}s (attempt {attempt}/{retries})...")
                time.sleep(wait)
    raise RuntimeError(f"Failed request to {url} after {retries} attempts: {last_err}")


def fetch_batches(
    url: str,
    villages: list[dict[str, Any]],
    extra_params: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch Open-Meteo hourly data in coordinate batches to minimize API calls."""
    all_raw: list[dict[str, Any]] = []
    all_rows: list[dict[str, Any]] = []

    for start in range(0, len(villages), BATCH_SIZE):
        batch = villages[start : start + BATCH_SIZE]
        params = {
            "latitude": ",".join(f"{v['latitude']:.4f}" for v in batch),
            "longitude": ",".join(f"{v['longitude']:.4f}" for v in batch),
            "hourly": ",".join(HOURLY_VARS),
            "timezone": "UTC",
            **extra_params,
        }
        payload = request_json_with_retry(url, params)
        # Open-Meteo returns a dict for 1 location and a list for >1 locations.
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(batch):
            raise RuntimeError(
                f"Expected {len(batch)} location payloads, got {len(items)}"
            )

        for village, item in zip(batch, items):
            all_raw.append(
                {
                    "village_id": village["id"],
                    "village_name": village["name"],
                    "requested_lat": village["latitude"],
                    "requested_lon": village["longitude"],
                    "response": item,
                }
            )
            hourly = item["hourly"]
            times = hourly["time"]
            grid_elev = item.get("elevation")
            for idx, t in enumerate(times):
                row: dict[str, Any] = {
                    "village_id": village["id"],
                    "village_name": village["name"],
                    "latitude": round(village["latitude"], 4),
                    "longitude": round(village["longitude"], 4),
                    "grid_lat": round(float(item.get("latitude", village["latitude"])), 4),
                    "grid_lon": round(float(item.get("longitude", village["longitude"])), 4),
                    "grid_elevation_m": grid_elev,
                    "time_utc": f"{t}:00Z" if len(t) == 16 else t,
                }
                for src_col, dst_col in COLUMN_RENAME.items():
                    vals = hourly.get(src_col)
                    row[dst_col] = vals[idx] if vals is not None else None
                all_rows.append(row)

        if start + BATCH_SIZE < len(villages):
            time.sleep(1.0)

    return all_raw, all_rows


def build_latest_summary(df: pd.DataFrame, now_utc: datetime) -> pd.DataFrame:
    """Summarize past 1h/3h/24h/72h rain, next-24h forecast rain, and current soil moisture."""
    df = df.copy()
    df["ts"] = pd.to_datetime(df["time_utc"], utc=True)
    # Anchor at the latest hour <= now_utc present in the dataset.
    cutoff = pd.Timestamp(now_utc).floor("h")
    avail_past = df.loc[df["ts"] <= cutoff, "ts"]
    ref_ts = avail_past.max() if not avail_past.empty else df["ts"].min()

    summaries: list[dict[str, Any]] = []
    for vid, grp in df.groupby("village_id", sort=True):
        grp = grp.sort_values("ts")
        cur_row = grp.loc[grp["ts"] == ref_ts]
        past_1h = grp.loc[(grp["ts"] > ref_ts - pd.Timedelta(hours=1)) & (grp["ts"] <= ref_ts), "precipitation_mm"]
        past_3h = grp.loc[(grp["ts"] > ref_ts - pd.Timedelta(hours=3)) & (grp["ts"] <= ref_ts), "precipitation_mm"]
        past_24h = grp.loc[(grp["ts"] > ref_ts - pd.Timedelta(hours=24)) & (grp["ts"] <= ref_ts), "precipitation_mm"]
        past_72h = grp.loc[(grp["ts"] > ref_ts - pd.Timedelta(hours=72)) & (grp["ts"] <= ref_ts), "precipitation_mm"]
        past_7d = grp.loc[(grp["ts"] > ref_ts - pd.Timedelta(hours=168)) & (grp["ts"] <= ref_ts), "precipitation_mm"]
        fcst_6h = grp.loc[(grp["ts"] > ref_ts) & (grp["ts"] <= ref_ts + pd.Timedelta(hours=6)), "precipitation_mm"]
        fcst_24h = grp.loc[(grp["ts"] > ref_ts) & (grp["ts"] <= ref_ts + pd.Timedelta(hours=24)), "precipitation_mm"]

        sm_07 = cur_row["soil_moisture_0_7cm"].iloc[0] if not cur_row.empty else None
        sm_728 = cur_row["soil_moisture_7_28cm"].iloc[0] if not cur_row.empty else None
        temp_c = cur_row["temperature_2m_c"].iloc[0] if not cur_row.empty else None

        summaries.append(
            {
                "village_id": vid,
                "village_name": grp["village_name"].iloc[0],
                "latitude": grp["latitude"].iloc[0],
                "longitude": grp["longitude"].iloc[0],
                "grid_elevation_m": grp["grid_elevation_m"].iloc[0],
                "reference_time_utc": ref_ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "rain_past_1h_mm": round(float(past_1h.fillna(0).sum()), 2),
                "rain_past_3h_mm": round(float(past_3h.fillna(0).sum()), 2),
                "rain_past_24h_mm": round(float(past_24h.fillna(0).sum()), 2),
                "rain_past_72h_mm": round(float(past_72h.fillna(0).sum()), 2),
                "rain_past_7d_mm": round(float(past_7d.fillna(0).sum()), 2),
                "rain_forecast_next_6h_mm": round(float(fcst_6h.fillna(0).sum()), 2),
                "rain_forecast_next_24h_mm": round(float(fcst_24h.fillna(0).sum()), 2),
                "soil_moisture_0_7cm": None if pd.isna(sm_07) else round(float(sm_07), 4),
                "soil_moisture_7_28cm": None if pd.isna(sm_728) else round(float(sm_728), 4),
                "temperature_2m_c": None if pd.isna(temp_c) else round(float(temp_c), 2),
                "is_weather_model": True,
            }
        )
    return pd.DataFrame(summaries)


def download_latest(villages: list[dict[str, Any]], now_utc: datetime) -> None:
    print("Downloading Open-Meteo latest hourly forecast (past 7 days + next 48h)...")
    raw_items, rows = fetch_batches(
        FORECAST_URL,
        villages,
        {"past_days": 7, "forecast_days": 2},
    )

    df = pd.DataFrame(rows)
    df["data_source"] = "open-meteo-forecast"
    df["is_weather_model"] = True

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    raw_path = RAW_DIR / "openmeteo_latest_raw.json"
    raw_meta = {
        "source": "Open-Meteo Forecast API",
        "url": FORECAST_URL,
        "attribution": ATTRIBUTION,
        "downloaded_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Values come from weather models, not physical village rain gauges.",
        "variables": HOURLY_VARS,
        "hourly_units": raw_items[0]["response"].get("hourly_units", {}),
        "village_count": len(villages),
        "past_days": 7,
        "forecast_days": 2,
        "items": raw_items,
    }
    raw_path.write_text(json.dumps(raw_meta, indent=2), encoding="utf-8")

    csv_path = PROCESSED_DIR / "weather_hourly.csv"
    df.to_csv(csv_path, index=False)

    summary_df = build_latest_summary(df, now_utc)
    summary_path = PROCESSED_DIR / "weather_summary_latest.csv"
    summary_df.to_csv(summary_path, index=False)

    null_stats = {
        col: int(df[col].isna().sum()) for col in COLUMN_RENAME.values()
    }
    print(f"  Saved raw JSON:     {raw_path} ({raw_path.stat().st_size / 1e6:.2f} MB)")
    print(f"  Saved hourly CSV:   {csv_path} ({len(df)} rows, {df['village_id'].nunique()} villages)")
    print(f"  Saved summary CSV:  {summary_path} ({len(summary_df)} rows)")
    print(f"  Time range (UTC):   {df['time_utc'].min()} .. {df['time_utc'].max()}")
    print(f"  Null counts:        {null_stats}")
    print(f"  Max hourly precip:  {df['precipitation_mm'].max():.2f} mm")


def download_replay_events(villages: list[dict[str, Any]], now_utc: datetime) -> None:
    REPLAY_DIR.mkdir(parents=True, exist_ok=True)
    manifest_entries: list[dict[str, Any]] = []

    for event in REPLAY_EVENTS:
        print(
            f"Downloading replay event '{event['slug']}' "
            f"({event['start_date']} to {event['end_date']})..."
        )
        raw_items, rows = fetch_batches(
            ARCHIVE_URL,
            villages,
            {
                "start_date": event["start_date"],
                "end_date": event["end_date"],
            },
        )
        df = pd.DataFrame(rows)
        df["data_source"] = "open-meteo-era5-archive"
        df["is_weather_model"] = True

        csv_path = REPLAY_DIR / f"{event['slug']}_hourly.csv"
        df.to_csv(csv_path, index=False)

        df_daily = df.copy()
        df_daily["date_utc"] = df_daily["time_utc"].str.slice(0, 10)
        daily_by_village = (
            df_daily.groupby(["village_id", "village_name", "date_utc"], as_index=False)[
                "precipitation_mm"
            ]
            .sum()
        )
        peak_row = daily_by_village.loc[daily_by_village["precipitation_mm"].idxmax()]
        peak_hour = df.loc[df["precipitation_mm"].idxmax()]

        entry = {
            **event,
            "file": csv_path.name,
            "rows": int(len(df)),
            "village_count": int(df["village_id"].nunique()),
            "time_start_utc": str(df["time_utc"].min()),
            "time_end_utc": str(df["time_utc"].max()),
            "hourly_units": raw_items[0]["response"].get("hourly_units", {}),
            "peak_daily_precip_mm": round(float(peak_row["precipitation_mm"]), 2),
            "peak_daily_village": f"{peak_row['village_id']} ({peak_row['village_name']})",
            "peak_daily_date_utc": str(peak_row["date_utc"]),
            "peak_hourly_precip_mm": round(float(peak_hour["precipitation_mm"]), 2),
            "peak_hourly_village": f"{peak_hour['village_id']} ({peak_hour['village_name']})",
            "peak_hourly_time_utc": str(peak_hour["time_utc"]),
            "null_soil_moisture_0_7cm": int(df["soil_moisture_0_7cm"].isna().sum()),
            "null_precipitation": int(df["precipitation_mm"].isna().sum()),
        }
        manifest_entries.append(entry)

        print(f"  Saved replay CSV:   {csv_path} ({len(df)} rows, {csv_path.stat().st_size / 1e6:.2f} MB)")
        print(
            f"  Peak daily precip:  {entry['peak_daily_precip_mm']} mm "
            f"at {entry['peak_daily_village']} on {entry['peak_daily_date_utc']}"
        )
        print(
            f"  Peak hourly precip: {entry['peak_hourly_precip_mm']} mm "
            f"at {entry['peak_hourly_village']} at {entry['peak_hourly_time_utc']}"
        )
        time.sleep(1.0)

    manifest_path = REPLAY_DIR / "replay_manifest.json"
    manifest = {
        "source": "Open-Meteo Historical Weather API (ERA5/ERA5-Land reanalysis)",
        "url": ARCHIVE_URL,
        "attribution": ATTRIBUTION,
        "downloaded_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "note": "Saved locally as offline demo replay fallback. Weather-model reanalysis, not gauge readings.",
        "events": manifest_entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved replay manifest: {manifest_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download Open-Meteo weather data for Week 2.")
    parser.add_argument("--skip-replay", action="store_true", help="Only fetch latest forecast window.")
    parser.add_argument("--only-replay", action="store_true", help="Only fetch historical replay datasets.")
    args = parser.parse_args()

    if args.skip_replay and args.only_replay:
        print("Cannot use --skip-replay and --only-replay together.")
        return 1

    villages = load_villages()
    now_utc = datetime.now(timezone.utc)
    print(f"Loaded {len(villages)} settlements from {VILLAGES_CSV}")

    if not args.only_replay:
        download_latest(villages, now_utc)
    if not args.skip_replay:
        download_replay_events(villages, now_utc)

    print("Open-Meteo download complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
