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

## Week 1 Status (Member A) — Complete
- [x] District selected: **Chamoli, Uttarakhand**
- [x] Village list created: [`data/processed/villages.csv`](data/processed/villages.csv) (44 settlements)
- [x] API / JSON output contract defined: [`schemas/risk_output.schema.json`](schemas/risk_output.schema.json) and [`docs/api_contract.md`](docs/api_contract.md)
- [x] Dummy payload generated for Member B's Week 2 map: [`data/processed/sample_risk_output.json`](data/processed/sample_risk_output.json)
- [x] Validation script built and run: [`src/validate_week1.py`](src/validate_week1.py)

## Project Structure
```text
Flash-Flood-Prediction-System/
├── data/
│   ├── raw/                        # Week 2+: SRTM 30m DEM, Open-Meteo, NASA GPM/landslide downloads
│   ├── processed/
│   │   ├── villages.csv            # Week 1: Master village list (44 Chamoli settlements)
│   │   └── sample_risk_output.json # Week 1: Dummy risk payload matching API contract
│   └── replay/                     # Week 2/7: Saved heavy-rain event snapshot for demo fallback
├── docs/
│   └── api_contract.md             # Agreed Member A <-> Member B data contract
├── schemas/
│   └── risk_output.schema.json     # Formal JSON Schema (Draft 2020-12)
├── src/
│   └── validate_week1.py           # Sanity checks for villages.csv and sample JSON
├── .gitignore
├── requirements.txt                # Member A Python dependencies (Weeks 2-6)
└── README.md
```

## Run Week 1 Validation
```powershell
python src/validate_week1.py
```

## Data Source Notes & Attribution (for Upcoming Weeks)
- **Settlement locations:** Compiled from public geographic references; verify final village names against official Chamoli district / Census records and OpenStreetMap.
- **Rainfall & soil moisture (Week 2):** Open-Meteo (free for non-commercial use under 10,000 calls/day; attribution required). Values come from **weather models, not village rain gauges**—state this openly in demos.
- **Satellite rainfall history (Week 2):** NASA GPM IMERG (requires free Earthdata login).
- **Past landslides (Week 3):** NASA landslide catalogs & GSI Bhukosh portal.
- **Elevation / slope / streams (Week 2–3):** SRTM 30 m DEM.
