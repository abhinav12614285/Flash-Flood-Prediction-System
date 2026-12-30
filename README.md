# Flash-Flood-Prediction-System
A comprehensive flash flood prediction system that integrates rainfall, soil moisture, slope stability, and historical disaster data, utilizes IoT sensors for real-time monitoring, issues hyper-local early warnings at village, ward level, and provides actionable lead time for evacuation and disaster preparations.

> **Student Prototype Disclaimer:** This is a college/hackathon prototype (SIH PS 26192) built on free weather-model data and simulated sensor inputs. It **must not** be used to issue real public warnings without official validation.

## Project Scope
- **District:** Chamoli, Uttarakhand (single district until Week 8)
- **Settlements:** 44 villages and key valley settlements across Alaknanda, Dhauliganga, Rishiganga, Birahi Ganga, Nandakini, Pindar, and Ramganga valleys
- **Forecast Window:** Next 6 to 24 hours
- **Risk Levels:** `Green`, `Yellow`, `Orange`, `Red` (alerts fired on `Orange` and `Red`)
- **Mode:** Software-only using free data sources (+ simulated IoT readings by Member B)

## Team Split
- **Member A (Member 1) — Data & Model:** Data collection, terrain slope/stream susceptibility, event spreadsheet, rule-based risk engine, ML comparison model, held-out year evaluation
- **Member B (Member 2) — App & Alerts:** FastAPI backend, SQLite/PostgreSQL database, React + Leaflet dashboard, Telegram/email alerts, sensor simulator script

## Week 0 Status (Member A) — Environment & Repo Setup
- [x] Python virtual environment (`.venv`) configured with **Member A** packages (`requests`, `pandas`, `numpy`, `rasterio`, `scikit-learn`, `xgboost`, `jsonschema`)
- [x] Folder structure created (`data/raw`, `data/processed`, `data/replay`, `docs`, `schemas`, `src`)
- [x] Reproducible setup script added: [`setup_env.ps1`](setup_env.ps1)
- [x] Environment verification script added: [`src/check_env.py`](src/check_env.py)

### Quick Setup & Activation (Windows PowerShell)
```powershell
.\setup_env.ps1              # First-time setup (creates .venv & installs packages)
.\.venv\Scripts\Activate.ps1 # Activate virtual environment
python src/check_env.py      # Verify packages, folders, and JSON Schema
```

## Week 1 Status (Member A) — Complete
- [x] District selected: **Chamoli, Uttarakhand**
- [x] Village list created: [`data/processed/villages.csv`](data/processed/villages.csv) (44 settlements)
- [x] API / JSON output contract defined: [`schemas/risk_output.schema.json`](schemas/risk_output.schema.json) and [`docs/api_contract.md`](docs/api_contract.md)
- [x] Dummy payload generated for Member B's Week 2 map: [`data/processed/sample_risk_output.json`](data/processed/sample_risk_output.json)
- [x] Validation script built and run: [`src/validate_week1.py`](src/validate_week1.py)

## Week 2 Status (Member A) — Complete
- [x] Downloaded Open-Meteo hourly rainfall & soil moisture (past 7 days + next 48 h forecast) for all 44 villages: [`data/processed/weather_hourly.csv`](data/processed/weather_hourly.csv), [`data/processed/weather_summary_latest.csv`](data/processed/weather_summary_latest.csv)
- [x] Saved two real historical heavy-rain replay datasets in `data/replay/` for offline demo fallback (`Oct 2021` extreme rain, `Aug 2023` heavy monsoon) + [`data/replay/replay_manifest.json`](data/replay/replay_manifest.json)
- [x] Downloaded & merged **SRTM 30 m DEM** tiles (`N30E079`, `N29E079`) into `data/raw/chamoli_dem_30m.tif` (git-ignored, `0.000%` voids, `620–7,801 m`) + [`data/raw/dem_metadata.json`](data/raw/dem_metadata.json) & [`data/processed/village_elevations.csv`](data/processed/village_elevations.csv)
- [x] Added reusable scripts: [`src/download_weather.py`](src/download_weather.py), [`src/download_elevation.py`](src/download_elevation.py), [`src/validate_week2.py`](src/validate_week2.py)
- [x] Documented sources, attribution & model-grid limitations: [`docs/week2_data_sources.md`](docs/week2_data_sources.md)

## Week 3 Status (Member A) — Complete
- [x] Built verified Chamoli historical disaster spreadsheet: [`data/processed/historical_events.csv`](data/processed/historical_events.csv) (`19` events, `1970–2025`: `16` rain-triggered + `3` non-rain hazards with source URLs)
- [x] Computed 30 m slope raster (`data/raw/chamoli_slope_deg.tif`, git-ignored, mean `29.8°`, max `84.2°`) & D8 priority-flood stream network (`max drainage = 1,175 km²`)
- [x] Generated fixed per-village susceptibility table (40% slope, 30% stream proximity, 30% past events): [`data/processed/village_susceptibility.csv`](data/processed/village_susceptibility.csv) and [`data/processed/village_susceptibility.json`](data/processed/village_susceptibility.json) (ready for Member B's backend/DB)
- [x] Added pipeline & validation scripts: [`src/compute_terrain_and_susceptibility.py`](src/compute_terrain_and_susceptibility.py), [`src/validate_week3.py`](src/validate_week3.py)
- [x] Documented methodology, caveats & handoff notes: [`docs/week3_susceptibility_and_events.md`](docs/week3_susceptibility_and_events.md)

## Project Structure
```text
Flash-Flood-Prediction-System/
├── data/
│   ├── raw/
│   │   ├── chamoli_dem_30m.tif              # Week 2: SRTM 30 m DEM GeoTIFF (git-ignored)
│   │   ├── chamoli_slope_deg.tif            # Week 3: 30 m slope raster in degrees (git-ignored)
│   │   ├── dem_metadata.json                # Week 2: DEM CRS, bounds, stats & tiles
│   │   └── openmeteo_latest_raw.json        # Week 2: Raw Open-Meteo API snapshot
│   ├── processed/
│   │   ├── villages.csv                     # Week 1: Master village list (44 Chamoli settlements)
│   │   ├── sample_risk_output.json          # Week 1: Dummy risk payload matching API contract
│   │   ├── weather_hourly.csv               # Week 2: Hourly rain & soil moisture (past 7d + 48h)
│   │   ├── weather_summary_latest.csv       # Week 2: Rolling 1h/3h/24h/72h & forecast summary
│   │   ├── village_elevations.csv           # Week 2: SRTM 30 m vs Open-Meteo grid elevations
│   │   ├── historical_events.csv            # Week 3: 19 verified Chamoli flood/landslide events
│   │   ├── village_susceptibility.csv       # Week 3: Slope, stream & past-event susceptibility table
│   │   └── village_susceptibility.json      # Week 3: Backend/DB-ready susceptibility payload
│   └── replay/
│       ├── chamoli_2021_10_extreme_rain_hourly.csv # Week 2: Oct 2021 extreme rain replay (ERA5)
│       ├── chamoli_2023_08_monsoon_hourly.csv      # Week 2: Aug 2023 heavy monsoon replay (ERA5)
│       └── replay_manifest.json             # Week 2: Replay event metadata
├── docs/
│   ├── api_contract.md                      # Agreed Member A <-> Member B data contract
│   ├── week2_data_sources.md                # Week 2: Sources, units, attribution & limitations
│   └── week3_susceptibility_and_events.md   # Week 3: Susceptibility methodology & event catalog
├── schemas/
│   └── risk_output.schema.json              # Formal JSON Schema (Draft 2020-12)
├── src/
│   ├── __init__.py
│   ├── check_env.py                         # Week 0: Verify packages, folders, and JSON Schema
│   ├── validate_week1.py                    # Week 1: Sanity checks for villages.csv and sample JSON
│   ├── download_weather.py                  # Week 2: Open-Meteo forecast & replay fetcher
│   ├── download_elevation.py                # Week 2: SRTM 30 m DEM downloader & merger
│   ├── validate_week2.py                    # Week 2: Checks for weather, replay & DEM outputs
│   ├── compute_terrain_and_susceptibility.py # Week 3: Slope, D8 streams & susceptibility scores
│   └── validate_week3.py                    # Week 3: Checks for events, slope & susceptibility
├── .gitignore
├── requirements.txt                         # Member A Python dependencies (Weeks 2-6)
├── setup_env.ps1                            # Week 0: Reproducible venv + install script
└── README.md
```

## Run Validation & Pipeline Refresh
```powershell
python src/validate_week1.py                     # Validate Week 1 CSV & sample JSON
python src/download_weather.py                   # Refresh Open-Meteo latest + replay datasets
python src/download_elevation.py                 # Rebuild local data/raw/chamoli_dem_30m.tif
python src/validate_week2.py                     # Validate Week 2 weather, replay & DEM data
python src/compute_terrain_and_susceptibility.py # Compute Week 3 slope, streams & susceptibility
python src/validate_week3.py                     # Validate Week 3 events & susceptibility table
```

## Data Source Notes & Attribution (for Upcoming Weeks)
- **Settlement locations:** Compiled from public geographic references; verify final village names against official Chamoli district / Census records and OpenStreetMap.
- **Rainfall & soil moisture (Week 2):** Open-Meteo (free for non-commercial use under 10,000 calls/day; attribution required). Values come from **weather models, not village rain gauges**—state this openly in demos.
- **Satellite rainfall history (Week 2):** NASA GPM IMERG (requires free Earthdata login).
- **Past landslides (Week 3):** NASA landslide catalogs & GSI Bhukosh portal.
- **Elevation / slope / streams (Week 2–3):** SRTM 30 m DEM.
