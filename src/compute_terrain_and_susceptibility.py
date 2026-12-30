"""Week 3: Compute terrain slope, stream proximity, historical-event exposure,
and fixed per-village susceptibility scores for Chamoli district.

Inputs:
    data/processed/villages.csv
    data/processed/historical_events.csv
    data/raw/chamoli_dem_30m.tif

Outputs:
    data/raw/chamoli_slope_deg.tif              (git-ignored diagnostic raster)
    data/processed/village_susceptibility.csv   (Member A Week 3 master table)
    data/processed/village_susceptibility.json  (Ready for Member B backend/DB)

Usage:
    python src/compute_terrain_and_susceptibility.py
"""

from __future__ import annotations

import heapq
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from scipy.ndimage import distance_transform_edt

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
EVENTS_CSV = ROOT / "data" / "processed" / "historical_events.csv"
DEM_TIF = ROOT / "data" / "raw" / "chamoli_dem_30m.tif"

SLOPE_TIF = ROOT / "data" / "raw" / "chamoli_slope_deg.tif"
OUT_CSV = ROOT / "data" / "processed" / "village_susceptibility.csv"
OUT_JSON = ROOT / "data" / "processed" / "village_susceptibility.json"

# Susceptibility weights (blueprint page 3: slope, distance to stream, past events nearby)
WEIGHT_SLOPE = 0.40
WEIGHT_STREAM = 0.30
WEIGHT_EVENTS = 0.30

# Physical normalization constants
SLOPE_LOW_DEG = 10.0
SLOPE_HIGH_DEG = 45.0
STREAM_MAJOR_DECAY_M = 1000.0
STREAM_TRIB_DECAY_M = 450.0
EVENT_DIST_DECAY_KM = 6.0
EVENT_EXPOSURE_SAT = 3.5

# Known coordinate QA notes flagged in Week 2
COORD_QA_NOTES = {
    "CHM019": "Week 2 QA: approximate Week 1 coordinate samples 3845 m ridge above Dhauliganga; verify Jhelam village center (~2988 m) against OSM.",
}


def haversine_km(lat1: float, lon1: float, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    r = 6371.0088
    phi1 = math.radians(lat1)
    phi2 = np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlam = np.radians(lon2 - lon1)
    a = np.sin(dphi / 2.0) ** 2 + math.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    return 2.0 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def compute_slope_raster(dem: np.ndarray, transform: rasterio.Affine, crs, nodata) -> tuple[np.ndarray, float, float]:
    """Compute terrain slope (degrees) from 30 m DEM with meter-scaled axes."""
    h, w = dem.shape
    dem_f = dem.astype(np.float32)
    if nodata is not None:
        dem_f = np.where(dem == nodata, np.nan, dem_f)

    res_x_deg = abs(transform.a)
    res_y_deg = abs(transform.e)
    dy_m = float(res_y_deg * 111_132.0)

    # Row-specific latitudes for exact E-W meter spacing
    row_lats = transform.f + (np.arange(h) + 0.5) * transform.e
    dx_m_rows = (res_x_deg * 111_320.0 * np.cos(np.radians(row_lats))).astype(np.float32)
    dx_m_mean = float(dx_m_rows.mean())

    dz_dy = np.gradient(dem_f, dy_m, axis=0)
    dz_dx = np.gradient(dem_f, axis=1) / dx_m_rows[:, None]
    slope_deg = np.degrees(np.arctan(np.sqrt(dz_dx * dz_dx + dz_dy * dz_dy))).astype(np.float32)

    profile = {
        "driver": "GTiff",
        "dtype": "float32",
        "nodata": -9999.0,
        "width": w,
        "height": h,
        "count": 1,
        "crs": crs,
        "transform": transform,
        "compress": "deflate",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }
    write_arr = np.where(np.isnan(slope_deg), -9999.0, slope_deg).astype(np.float32)
    with rasterio.open(SLOPE_TIF, "w", **profile) as dst:
        dst.write(write_arr, 1)
        dst.update_tags(
            SOURCE="Derived from data/raw/chamoli_dem_30m.tif",
            UNITS="degrees",
        )
    return slope_deg, dx_m_mean, dy_m


def priority_flood_fill(elev: np.ndarray) -> np.ndarray:
    """Fill local depressions so D8 flow routing creates continuous valley streams."""
    h, w = elev.shape
    filled = elev.astype(np.float32).copy()
    visited = np.zeros((h, w), dtype=bool)
    heap: list[tuple[float, int, int]] = []

    # Seed with all perimeter cells
    for r in range(h):
        for c in (0, w - 1):
            visited[r, c] = True
            heapq.heappush(heap, (float(filled[r, c]), r, c))
    for c in range(1, w - 1):
        for r in (0, h - 1):
            visited[r, c] = True
            heapq.heappush(heap, (float(filled[r, c]), r, c))

    eps = 1e-4
    neighbors = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
    heappop = heapq.heappop
    heappush = heapq.heappush

    while heap:
        z, r, c = heappop(heap)
        for dr, dc in neighbors:
            nr = r + dr
            nc = c + dc
            if 0 <= nr < h and 0 <= nc < w and not visited[nr, nc]:
                visited[nr, nc] = True
                nz = float(filled[nr, nc])
                if nz <= z:
                    nz = z + eps
                    filled[nr, nc] = nz
                heappush(heap, (nz, nr, nc))
    return filled


def compute_stream_distance_grids(
    dem: np.ndarray,
    dx_m_30: float,
    dy_m_30: float,
    factor: int = 4,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    """Compute D8 flow accumulation on a downsampled hydrologically filled grid.

    Returns distance-to-tributary-stream (m), distance-to-major-river (m), and
    accumulation grid (km² drainage area per cell).
    """
    t0 = time.perf_counter()
    h, w = dem.shape
    nh = h // factor
    nw = w // factor
    # Use block minimum elevation to keep narrow Himalayan valley bottoms intact
    trimmed = dem[: nh * factor, : nw * factor].astype(np.float32)
    coarse = trimmed.reshape(nh, factor, nw, factor).min(axis=(1, 3))

    dy_c = dy_m_30 * factor
    dx_c = dx_m_30 * factor
    cell_area_km2 = (dx_c * dy_c) / 1e6

    print(f"  Running priority-flood depression filling on {nw}x{nh} (~{dx_c:.0f}x{dy_c:.0f} m) grid...")
    filled = priority_flood_fill(coarse)

    # D8 steepest descent direction
    offsets = [
        (-1, -1, math.hypot(dy_c, dx_c)),
        (-1, 0, dy_c),
        (-1, 1, math.hypot(dy_c, dx_c)),
        (0, -1, dx_c),
        (0, 1, dx_c),
        (1, -1, math.hypot(dy_c, dx_c)),
        (1, 0, dy_c),
        (1, 1, math.hypot(dy_c, dx_c)),
    ]
    max_slope = np.zeros((nh, nw), dtype=np.float32)
    best_dr = np.zeros((nh, nw), dtype=np.int8)
    best_dc = np.zeros((nh, nw), dtype=np.int8)

    for dr, dc, dist in offsets:
        r_src = slice(max(0, -dr), nh - max(0, dr))
        c_src = slice(max(0, -dc), nw - max(0, dc))
        r_dst = slice(max(0, dr), nh - max(0, -dr))
        c_dst = slice(max(0, dc), nw - max(0, -dc))
        slope = (filled[r_src, c_src] - filled[r_dst, c_dst]) / dist
        better = slope > max_slope[r_src, c_src]
        ms_view = max_slope[r_src, c_src]
        ms_view[better] = slope[better]
        bdr_view = best_dr[r_src, c_src]
        bdc_view = best_dc[r_src, c_src]
        bdr_view[better] = dr
        bdc_view[better] = dc

    # Sort cells from highest to lowest elevation for single-pass accumulation
    order = np.argsort(filled.ravel())[::-1]
    accum = np.ones((nh, nw), dtype=np.int32)
    flat_accum = accum.ravel()
    flat_dr = best_dr.ravel()
    flat_dc = best_dc.ravel()
    flat_has = (max_slope.ravel() > 0)

    # Single topological accumulation pass
    for idx in order:
        if flat_has[idx]:
            r = int(idx // nw)
            c = int(idx % nw)
            nidx = (r + int(flat_dr[idx])) * nw + (c + int(flat_dc[idx]))
            flat_accum[nidx] += flat_accum[idx]

    drainage_km2 = accum.astype(np.float32) * cell_area_km2
    trib_mask = drainage_km2 >= 0.5   # ~0.5 km² drainage: tributary / mountain nala
    major_mask = drainage_km2 >= 5.0  # ~5.0 km² drainage: major river / trunk valley

    dist_trib_m = distance_transform_edt(~trib_mask, sampling=(dy_c, dx_c)).astype(np.float32)
    dist_major_m = distance_transform_edt(~major_mask, sampling=(dy_c, dx_c)).astype(np.float32)

    elapsed = time.perf_counter() - t0
    print(
        f"  Stream network built in {elapsed:.1f}s "
        f"(trib cells={int(trib_mask.sum())}, major cells={int(major_mask.sum())}, "
        f"max drainage={float(drainage_km2.max()):.0f} km²)"
    )
    return dist_trib_m, dist_major_m, drainage_km2, factor


def susceptibility_tier(score: float) -> str:
    if score >= 75.0:
        return "Very High"
    if score >= 55.0:
        return "High"
    if score >= 35.0:
        return "Moderate"
    return "Low"


def build_reasons(
    slope_mean: float,
    slope_p90: float,
    dist_major_m: float,
    dist_trib_m: float,
    events_10km: int,
    nearest_event_km: float,
    nearest_event_name: str,
) -> list[str]:
    reasons: list[str] = []
    if slope_p90 >= 38.0 or slope_mean >= 30.0:
        reasons.append(f"Very steep surrounding slope (mean {slope_mean:.1f}°, p90 {slope_p90:.1f}°)")
    elif slope_p90 >= 28.0 or slope_mean >= 22.0:
        reasons.append(f"Steep hillslope terrain (mean {slope_mean:.1f}°, p90 {slope_p90:.1f}°)")

    if dist_major_m <= 400.0:
        reasons.append(f"Very close to major river channel ({dist_major_m:.0f} m)")
    elif dist_major_m <= 1000.0:
        reasons.append(f"Near major river corridor ({dist_major_m:.0f} m)")
    elif dist_trib_m <= 300.0:
        reasons.append(f"Near tributary stream ({dist_trib_m:.0f} m)")

    if events_10km >= 3:
        reasons.append(f"{events_10km} documented events within 10 km (nearest: {nearest_event_name}, {nearest_event_km:.1f} km)")
    elif events_10km >= 1:
        reasons.append(f"Near past disaster zone: {nearest_event_name} ({nearest_event_km:.1f} km)")

    if not reasons:
        reasons.append("Lower relative slope, stream, and recorded-event exposure")
    return reasons[:4]


def main() -> int:
    villages = pd.read_csv(VILLAGES_CSV)
    events = pd.read_csv(EVENTS_CSV)
    print(f"Loaded {len(villages)} villages and {len(events)} verified historical events.")

    with rasterio.open(DEM_TIF) as src:
        dem = src.read(1)
        transform = src.transform
        crs = src.crs
        nodata = src.nodata

    print("Computing 30 m terrain slope raster...")
    slope_deg, dx_m_30, dy_m_30 = compute_slope_raster(dem, transform, crs, nodata)
    print(f"  Saved slope raster: {SLOPE_TIF} ({SLOPE_TIF.stat().st_size / 1e6:.2f} MB)")

    print("Extracting DEM stream network & distances...")
    dist_trib_m, dist_major_m, drainage_km2, factor = compute_stream_distance_grids(
        dem, dx_m_30, dy_m_30, factor=4
    )

    h, w = dem.shape
    nh, nw = dist_trib_m.shape
    ev_lats = events["latitude"].to_numpy(dtype=float)
    ev_lons = events["longitude"].to_numpy(dtype=float)
    ev_weights = events["severity_weight"].to_numpy(dtype=float)
    ev_names = events["location_name"].astype(str).tolist()
    ev_dates = events["date"].astype(str).tolist()

    r_250 = max(1, round(250.0 / ((dx_m_30 + dy_m_30) / 2.0)))   # ~8 px
    r_500 = max(2, round(500.0 / ((dx_m_30 + dy_m_30) / 2.0)))   # ~17 px

    records: list[dict] = []
    for _, v in villages.iterrows():
        vid = str(v["id"]).strip()
        lat = float(v["latitude"])
        lon = float(v["longitude"])

        col_f, row_f = (~transform) * (lon, lat)
        row = int(np.clip(round(row_f), 0, h - 1))
        col = int(np.clip(round(col_f), 0, w - 1))

        elev_m = float(dem[row, col])
        pt_slope = float(slope_deg[row, col])

        r0, r1 = max(0, row - r_250), min(h, row + r_250 + 1)
        c0, c1 = max(0, col - r_250), min(w, col + r_250 + 1)
        win_250 = slope_deg[r0:r1, c0:c1]
        slope_mean_250 = float(np.nanmean(win_250))

        rr0, rr1 = max(0, row - r_500), min(h, row + r_500 + 1)
        cc0, cc1 = max(0, col - r_500), min(w, col + r_500 + 1)
        win_500 = slope_deg[rr0:rr1, cc0:cc1]
        dem_500 = dem[rr0:rr1, cc0:cc1]
        slope_p90_500 = float(np.nanpercentile(win_500, 90))
        relief_500 = float(np.max(dem_500) - np.min(dem_500))

        # Stream distances from coarse hydrologically routed grid
        cr = int(np.clip(row // factor, 0, nh - 1))
        cc = int(np.clip(col // factor, 0, nw - 1))
        d_trib = float(dist_trib_m[cr, cc])
        d_major = float(dist_major_m[cr, cc])
        local_drainage = float(drainage_km2[cr, cc])

        # Historical event proximity
        dists_km = haversine_km(lat, lon, ev_lats, ev_lons)
        nearest_idx = int(np.argmin(dists_km))
        nearest_km = float(dists_km[nearest_idx])
        events_5km = int((dists_km <= 5.0).sum())
        events_10km = int((dists_km <= 10.0).sum())
        events_20km = int((dists_km <= 20.0).sum())
        weighted_exposure = float(np.sum(ev_weights * np.exp(-dists_km / EVENT_DIST_DECAY_KM)))

        # Normalized 0-100 component scores
        slope_metric = 0.5 * slope_mean_250 + 0.5 * slope_p90_500
        slope_score = float(np.clip((slope_metric - SLOPE_LOW_DEG) / (SLOPE_HIGH_DEG - SLOPE_LOW_DEG) * 100.0, 0.0, 100.0))

        stream_major_score = 100.0 * math.exp(-d_major / STREAM_MAJOR_DECAY_M)
        stream_trib_score = 100.0 * math.exp(-d_trib / STREAM_TRIB_DECAY_M)
        stream_score = 0.65 * stream_major_score + 0.35 * stream_trib_score

        event_score = 100.0 * (1.0 - math.exp(-weighted_exposure / EVENT_EXPOSURE_SAT))

        total_score = round(
            WEIGHT_SLOPE * slope_score + WEIGHT_STREAM * stream_score + WEIGHT_EVENTS * event_score,
            1,
        )
        tier = susceptibility_tier(total_score)
        reasons = build_reasons(
            slope_mean_250,
            slope_p90_500,
            d_major,
            d_trib,
            events_10km,
            nearest_km,
            ev_names[nearest_idx],
        )

        records.append(
            {
                "id": vid,
                "name": str(v["name"]).strip(),
                "block_tehsil": str(v["block_tehsil"]).strip(),
                "river_valley": str(v["river_valley"]).strip(),
                "settlement_type": str(v["settlement_type"]).strip(),
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "elevation_m": round(elev_m, 1),
                "slope_point_deg": round(pt_slope, 2),
                "slope_mean_250m_deg": round(slope_mean_250, 2),
                "slope_p90_500m_deg": round(slope_p90_500, 2),
                "relief_500m_m": round(relief_500, 1),
                "dist_to_stream_m": round(d_trib, 1),
                "dist_to_major_river_m": round(d_major, 1),
                "local_drainage_km2": round(local_drainage, 2),
                "nearest_event_km": round(nearest_km, 2),
                "nearest_event_label": f"{ev_names[nearest_idx]} ({ev_dates[nearest_idx]})",
                "events_within_5km": events_5km,
                "events_within_10km": events_10km,
                "events_within_20km": events_20km,
                "weighted_event_exposure": round(weighted_exposure, 3),
                "slope_score": round(slope_score, 1),
                "stream_score": round(stream_score, 1),
                "event_score": round(event_score, 1),
                "susceptibility_score": total_score,
                "susceptibility_tier": tier,
                "top_factors": " | ".join(reasons),
                "coord_qa_flag": vid in COORD_QA_NOTES,
                "coord_qa_note": COORD_QA_NOTES.get(vid, ""),
            }
        )

    out_df = pd.DataFrame(records).sort_values("id").reset_index(drop=True)
    out_df.to_csv(OUT_CSV, index=False)

    payload = {
        "district": "Chamoli, Uttarakhand",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "version": "week3-v1",
        "weights": {
            "slope": WEIGHT_SLOPE,
            "stream_proximity": WEIGHT_STREAM,
            "past_events": WEIGHT_EVENTS,
        },
        "sources": {
            "dem": "data/raw/chamoli_dem_30m.tif (SRTMGL1 30 m)",
            "events": "data/processed/historical_events.csv (19 verified events, 1970-2025)",
        },
        "village_count": int(len(out_df)),
        "villages": [
            {
                **{k: v for k, v in row.items() if k != "top_factors"},
                "top_factors": [s.strip() for s in str(row["top_factors"]).split("|") if s.strip()],
            }
            for row in out_df.to_dict(orient="records")
        ],
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"\nSaved susceptibility table: {OUT_CSV} ({len(out_df)} rows)")
    print(f"Saved susceptibility JSON:  {OUT_JSON}")
    print("\nTier distribution:")
    print(out_df["susceptibility_tier"].value_counts().to_dict())
    print("\nTop 10 most susceptible settlements:")
    cols = ["id", "name", "slope_mean_250m_deg", "dist_to_major_river_m", "events_within_10km", "susceptibility_score", "susceptibility_tier"]
    print(out_df.sort_values("susceptibility_score", ascending=False)[cols].head(10).to_string(index=False))
    print("\nLowest 5 susceptibility settlements:")
    print(out_df.sort_values("susceptibility_score", ascending=True)[cols].head(5).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
