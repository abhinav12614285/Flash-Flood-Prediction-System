# Week 2 Data Sources & Inventory (Member A)

This document records every dataset downloaded in **Week 2** for Chamoli district (`44` settlements in [`data/processed/villages.csv`](../data/processed/villages.csv)), including attribution, limitations, and how to reproduce the downloads.

> **Important Disclosure for Demos & Report:**
> - **Open-Meteo** values come from **gridded weather models / reanalysis**, **not** physical rain gauges inside each village. Nearby villages frequently fall inside the same model grid cell (for example, `CHM008`–`CHM010` and `CHM013`–`CHM014` receive identical rain values in the latest fetch), so localized cloudbursts can be missed or smoothed.
> - **Student Prototype:** Must not be used to issue real public warnings without official validation.

---

## 1. Rainfall & Soil Moisture (Open-Meteo)

- **Source:** Open-Meteo Forecast API (`https://api.open-meteo.com/v1/forecast`) and Historical Weather API (`https://archive-api.open-meteo.com/v1/archive`)
- **Attribution (required):** Weather data by Open-Meteo.com (CC BY 4.0; free for non-commercial use under 10,000 calls/day, no API key required)
- **Script:** [`src/download_weather.py`](../src/download_weather.py)
- **Download timestamp:** `2026-12-30T06:24Z`
- **API efficiency:** Batched 22 villages per request (only 2 HTTP calls per dataset)

### Outputs
| File | Description | Rows | Coverage (UTC) |
| :--- | :--- | ---: | :--- |
| `data/raw/openmeteo_latest_raw.json` | Raw API response + units & attribution metadata | — | `2026-12-23` .. `2026-12-31` |
| `data/processed/weather_hourly.csv` | Tidy hourly rainfall, snowfall, soil moisture, temp, RH for 44 villages | `9,504` | `2026-12-23T00:00Z` .. `2026-12-31T23:00Z` |
| `data/processed/weather_summary_latest.csv` | Per-village rolling 1h/3h/24h/72h/7d rain + next-6h/24h forecast + soil moisture | `44` | Reference `2026-12-30T06:00Z` |
| `data/replay/chamoli_2021_10_extreme_rain_hourly.csv` | Offline replay: Oct 2021 Uttarakhand extreme rain event (ERA5) | `8,448` | `2021-10-13` .. `2021-10-20` (peak `176.4 mm/day` at Dewal on `2021-10-18`) |
| `data/replay/chamoli_2023_08_monsoon_hourly.csv` | Offline replay: Aug 2023 Chamoli heavy monsoon event (ERA5) | `10,560` | `2023-08-07` .. `2023-08-16` (peak `275.1 mm/day` at Gauchar on `2023-08-13`) |
| `data/replay/replay_manifest.json` | Summary metadata for both replay events | — | — |

### Variables & Units
- `precipitation_mm` (`mm`) — total hourly precipitation (rain + snow water equivalent)
- `rain_mm` (`mm`) — liquid rain component
- `snowfall_cm` (`cm`) — snowfall (relevant at high-altitude villages such as Mana, Badrinath, Malari)
- `soil_moisture_0_7cm` (`m³/m³`) — shallow topsoil moisture
- `soil_moisture_7_28cm` (`m³/m³`) — subsurface root-zone soil moisture
- `temperature_2m_c` (`°C`) — 2 m air temperature
- `relative_humidity_2m_pct` (`%`) — 2 m relative humidity

All three weather datasets have **0 null values** across all 7 variables.

---

## 2. Elevation Data (SRTM 30 m DEM)

- **Source:** SRTMGL1 (1 arc-second, ~30 m) via AWS Open Data Terrain Tiles (Skadi public mirror: `https://elevation-tiles-prod.s3.amazonaws.com/skadi`) — no API key or Earthdata login required
- **Tiles merged:** `N30E079` (all 44 villages) + `N29E079` (southern terrain buffer for Gwaldam at `30.02°N`)
- **Script:** [`src/download_elevation.py`](../src/download_elevation.py)

### Outputs
| File | Git Status | Details |
| :--- | :--- | :--- |
| `data/raw/chamoli_dem_30m.tif` | Ignored (`.gitignore`) | `12.63 MB` DEFLATE-compressed GeoTIFF, `EPSG:4326`, `3600 × 3960` px |
| `data/raw/dem_metadata.json` | Tracked | Bounding box, CRS, resolution, min/max/mean elevation, void count |
| `data/processed/village_elevations.csv` | Tracked | Sampled SRTM 30 m elevation vs Open-Meteo grid elevation for all 44 villages |

### Key DEM Stats
- **Crop bounding box:** `lat 29.85–30.95°N`, `lon 79.00–80.00°E`
- **Approx ground resolution at 30.4°N:** `26.67 m (E-W) × 30.87 m (N-S)`
- **Elevation range:** `620 m` to `7,801 m` (mean `3,227.4 m`)
- **Void / nodata pixels:** `0` (`0.000%`)
- **Village elevation range:** `765 m` (Karnaprayag) to `3,845 m` (Jhelum coordinate check below), `0` missing

### Coordinate QA Note for Week 3
- `CHM019` (`Jhelum`, `30.5600, 79.7300`) sampled at `3,845 m`, which appears to sit up the valley wall rather than on the Dhauliganga road corridor (~2,500–2,800 m). Double-check village coordinates against OpenStreetMap / official Census records before finalizing Week 3 slope and stream-distance scores.
- `CHM020` (`Juma`) also shows an `86 m` difference between SRTM 30 m and the Open-Meteo grid elevation (`2,612 m` vs `2,698 m`), reflecting steep Himalayan terrain smoothing in coarse weather models.

---

## 3. Optional Supplemental Source (Deferred / Not Required Yet)
- **NASA GPM IMERG (satellite rain history):** Requires a free NASA Earthdata login. Open-Meteo ERA5 archive currently covers our Week 2–6 historical replay and rainfall baseline cleanly without credential overhead.

---

## 4. Reproduce & Validate
```powershell
.\.venv\Scripts\Activate.ps1
python src/download_weather.py     # Refresh Open-Meteo latest + replay datasets
python src/download_elevation.py   # Rebuild data/raw/chamoli_dem_30m.tif & village_elevations.csv
python src/validate_week2.py       # Run all Week 2 checks
```
