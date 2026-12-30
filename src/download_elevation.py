"""Week 2: Download SRTM 30 m DEM tiles covering Chamoli district.

Uses AWS Open Data Terrain Tiles (Skadi SRTMGL1, 1 arc-second / ~30 m, public
HTTPS, no API key or login required). Downloads N30E079 and N29E079 (southern
buffer for Gwaldam at 30.02°N), merges and crops them into a compressed GeoTIFF:
    data/raw/chamoli_dem_30m.tif  (git-ignored via data/raw/*.tif)

Also writes tracked metadata & per-village elevation sanity checks:
    data/raw/dem_metadata.json
    data/processed/village_elevations.csv

Note: Slope and stream-distance susceptibility scores are Week 3 work.

Usage:
    python src/download_elevation.py
    python src/download_elevation.py --keep-hgt
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.merge import merge
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
WEATHER_SUMMARY_CSV = ROOT / "data" / "processed" / "weather_summary_latest.csv"
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

OUTPUT_TIF = RAW_DIR / "chamoli_dem_30m.tif"
METADATA_JSON = RAW_DIR / "dem_metadata.json"
ELEVATIONS_CSV = PROCESSED_DIR / "village_elevations.csv"

# Public AWS Skadi mirror of SRTMGL1 (1 arc-second ~30 m)
SKADI_BASE_URL = "https://elevation-tiles-prod.s3.amazonaws.com/skadi"
TILES = [
    ("N30", "N30E079"),  # Covers 30N-31N, 79E-80E (all 44 Chamoli villages)
    ("N29", "N29E079"),  # Covers 29N-30N, 79E-80E (southern buffer for Gwaldam at 30.02N)
]

# Study crop bbox covering all Chamoli villages with ~10-15 km margin on all sides
CROP_BBOX = {
    "west": 79.00,
    "south": 29.85,
    "east": 80.00,
    "north": 30.95,
}


def download_file(url: str, dest: Path) -> int:
    print(f"Downloading {url} ...")
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        total = 0
        with dest.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
    print(f"  Saved {dest.name} ({total / 1e6:.2f} MB)")
    return total


def build_chamoli_dem(keep_hgt: bool = False) -> dict:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    work_dir = RAW_DIR / "srtm_hgt_cache" if keep_hgt else Path(tempfile.mkdtemp(prefix="chamoli_srtm_"))
    work_dir.mkdir(parents=True, exist_ok=True)

    hgt_paths: list[Path] = []
    downloaded_bytes = 0
    try:
        for folder, tile in TILES:
            gz_path = work_dir / f"{tile}.hgt.gz"
            hgt_path = work_dir / f"{tile}.hgt"
            if not hgt_path.exists():
                url = f"{SKADI_BASE_URL}/{folder}/{tile}.hgt.gz"
                if not gz_path.exists():
                    downloaded_bytes += download_file(url, gz_path)
                print(f"  Decompressing {gz_path.name} -> {hgt_path.name} ...")
                with gzip.open(gz_path, "rb") as src, hgt_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            else:
                print(f"  Using cached {hgt_path.name}")
            hgt_paths.append(hgt_path)

        print("Merging and cropping SRTM 30 m tiles to Chamoli bounding box...")
        datasets = [rasterio.open(p) for p in hgt_paths]
        try:
            mosaic, mosaic_transform = merge(
                datasets,
                bounds=(
                    CROP_BBOX["west"],
                    CROP_BBOX["south"],
                    CROP_BBOX["east"],
                    CROP_BBOX["north"],
                ),
                nodata=-32768,
            )
            crs = datasets[0].crs
            res = datasets[0].res
        finally:
            for ds in datasets:
                ds.close()

        arr = mosaic[0].astype(np.int16)
        nodata_val = -32768
        valid_mask = arr != nodata_val
        void_count = int((~valid_mask).sum())
        total_pixels = int(arr.size)
        void_pct = round(100.0 * void_count / total_pixels, 4)

        valid_vals = arr[valid_mask]
        min_elev = int(valid_vals.min()) if valid_vals.size else None
        max_elev = int(valid_vals.max()) if valid_vals.size else None
        mean_elev = round(float(valid_vals.mean()), 1) if valid_vals.size else None

        profile = {
            "driver": "GTiff",
            "dtype": "int16",
            "nodata": nodata_val,
            "width": arr.shape[1],
            "height": arr.shape[0],
            "count": 1,
            "crs": crs,
            "transform": mosaic_transform,
            "compress": "deflate",
            "predictor": 2,
            "tiled": True,
            "blockxsize": 256,
            "blockysize": 256,
        }
        with rasterio.open(OUTPUT_TIF, "w", **profile) as dst:
            dst.write(arr, 1)
            dst.update_tags(
                SOURCE="SRTMGL1 (1 arc-second / ~30m) via AWS Open Data Terrain Tiles (Skadi)",
                TILES=",".join(t for _, t in TILES),
                DISTRICT="Chamoli, Uttarakhand",
                UNITS="meters above sea level",
            )

        # Approximate ground pixel size in meters at Chamoli center latitude (30.4N)
        center_lat_rad = math.radians(30.4)
        res_x_deg, res_y_deg = abs(res[0]), abs(res[1])
        pixel_m_ns = round(res_y_deg * 111_132.0, 2)
        pixel_m_ew = round(res_x_deg * 111_320.0 * math.cos(center_lat_rad), 2)

        meta = {
            "source": "SRTMGL1 1 arc-second (~30 m) via AWS Open Data Terrain Tiles (Skadi)",
            "source_url_pattern": f"{SKADI_BASE_URL}/<LAT>/<TILE>.hgt.gz",
            "tiles": [t for _, t in TILES],
            "output_file": "data/raw/chamoli_dem_30m.tif",
            "output_size_mb": round(OUTPUT_TIF.stat().st_size / 1e6, 2),
            "downloaded_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "crs": str(crs),
            "crop_bbox": CROP_BBOX,
            "width_px": int(arr.shape[1]),
            "height_px": int(arr.shape[0]),
            "total_pixels": total_pixels,
            "resolution_deg": {"x": round(res_x_deg, 8), "y": round(res_y_deg, 8)},
            "approx_resolution_m_at_30_4N": {"east_west_m": pixel_m_ew, "north_south_m": pixel_m_ns},
            "nodata_value": nodata_val,
            "void_pixels": void_count,
            "void_percent": void_pct,
            "elevation_stats_m": {
                "min": min_elev,
                "max": max_elev,
                "mean": mean_elev,
            },
            "git_note": "GeoTIFF is ignored by .gitignore (data/raw/*.tif). Re-run src/download_elevation.py to recreate locally.",
        }
        METADATA_JSON.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

        print(f"  Saved DEM GeoTIFF:  {OUTPUT_TIF} ({meta['output_size_mb']} MB)")
        print(f"  Shape / CRS:        {arr.shape[1]} x {arr.shape[0]} px, {crs}")
        print(f"  Approx resolution:  {pixel_m_ew} m (E-W) x {pixel_m_ns} m (N-S)")
        print(f"  Elevation range:    {min_elev} m to {max_elev} m (mean {mean_elev} m)")
        print(f"  Void pixels:        {void_count} ({void_pct}%)")
        print(f"  Saved metadata:     {METADATA_JSON}")
        return meta
    finally:
        if not keep_hgt and work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def sample_village_elevations() -> None:
    """Sample the 30 m DEM at every village coordinate as a Week 2 sanity check."""
    with VILLAGES_CSV.open("r", encoding="utf-8", newline="") as f:
        villages = list(csv.DictReader(f))

    openmeteo_elev: dict[str, float] = {}
    if WEATHER_SUMMARY_CSV.exists():
        wdf = pd.read_csv(WEATHER_SUMMARY_CSV)
        for _, row in wdf.iterrows():
            if pd.notna(row.get("grid_elevation_m")):
                openmeteo_elev[str(row["village_id"])] = float(row["grid_elevation_m"])

    coords = [(float(v["longitude"]), float(v["latitude"])) for v in villages]
    out_rows: list[dict] = []
    with rasterio.open(OUTPUT_TIF) as src:
        nodata = src.nodata
        samples = list(src.sample(coords))
        for v, sample in zip(villages, samples):
            raw_val = int(sample[0])
            dem_elev = None if raw_val == nodata else raw_val
            vid = v["id"].strip()
            om_elev = openmeteo_elev.get(vid)
            diff = round(dem_elev - om_elev, 1) if (dem_elev is not None and om_elev is not None) else None
            out_rows.append(
                {
                    "id": vid,
                    "name": v["name"].strip(),
                    "block_tehsil": v["block_tehsil"].strip(),
                    "river_valley": v["river_valley"].strip(),
                    "latitude": round(float(v["latitude"]), 4),
                    "longitude": round(float(v["longitude"]), 4),
                    "srtm_30m_elevation_m": dem_elev,
                    "openmeteo_grid_elevation_m": om_elev,
                    "dem_minus_model_grid_m": diff,
                }
            )

    out_df = pd.DataFrame(out_rows)
    out_df.to_csv(ELEVATIONS_CSV, index=False)
    missing = int(out_df["srtm_30m_elevation_m"].isna().sum())
    print(f"Saved village elevations: {ELEVATIONS_CSV} ({len(out_df)} villages, missing={missing})")
    print(
        f"  Village elevation range: "
        f"{out_df['srtm_30m_elevation_m'].min()} m to {out_df['srtm_30m_elevation_m'].max()} m"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Download SRTM 30 m DEM for Chamoli district.")
    parser.add_argument(
        "--keep-hgt",
        action="store_true",
        help="Keep raw .hgt/.hgt.gz files under data/raw/srtm_hgt_cache/",
    )
    args = parser.parse_args()

    build_chamoli_dem(keep_hgt=args.keep_hgt)
    sample_village_elevations()
    print("SRTM 30 m DEM download complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
