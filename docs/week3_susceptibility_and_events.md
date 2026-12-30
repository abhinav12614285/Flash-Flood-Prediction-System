# Week 3: Slope Scores, Stream Proximity & Historical Events (Member A)

This document details **Member A's Week 3 deliverables**:
1. **Verified Historical Event Spreadsheet:** [`data/processed/historical_events.csv`](../data/processed/historical_events.csv) (`19` documented Chamoli events, `1970–2025`)
2. **Terrain & Susceptibility Pipeline:** [`src/compute_terrain_and_susceptibility.py`](../src/compute_terrain_and_susceptibility.py)
3. **Fixed Per-Village Susceptibility Table (CSV + JSON for Member B's backend/DB):**
   - [`data/processed/village_susceptibility.csv`](../data/processed/village_susceptibility.csv)
   - [`data/processed/village_susceptibility.json`](../data/processed/village_susceptibility.json)
4. **Validation Script:** [`src/validate_week3.py`](../src/validate_week3.py)

---

## 1. Historical Event Spreadsheet (`historical_events.csv`)

- **Coverage:** `19` individually verified events across Chamoli district (`1970–2025`) compiled from official agencies and news/research reports (NIDM, IMD, ReliefWeb, ICIMOD, FloodList, ResearchGate, The Hindu, NDTV, Down To Earth, ThePrint, New Indian Express, ETV Bharat, DD News, Telangana Today).
- **Breakdown:**
  - `16` **rainfall-triggered events** (`rain_event_label = 1`): flash floods, cloudbursts, landslides, and debris flows — directly usable for Week 5–6 ML/rule evaluation.
  - `3` **non-rainfall hazard events** (`rain_event_label = 0`): Feb 2021 Rishiganga–Dhauliganga rock-ice avalanche flash flood (`EVT010`, `EVT011`) and Jan 2023 Joshimath land subsidence (`EVT013`). Included in static **susceptibility** (past hazard exposure) while clearly flagged so rainfall-triggered ML models can exclude them when training on rain vs non-rain days.
- **Severity Weights:** `moderate = 1.0`, `major = 2.0`, `catastrophic = 3.0`.
- **Links to Week 2 Replays:**
  - `EVT012` (`2021-10-18`, Pipalkoti) aligns with `data/replay/chamoli_2021_10_extreme_rain_hourly.csv`.
  - `EVT014` (`2023-08-14`, Vishnuprayag–Pagalnala) & `EVT015` (`2023-08-15`, Helang) align with `data/replay/chamoli_2023_08_monsoon_hourly.csv`.
- **Known Source Bias (state openly in demos):** Public disaster reports skew toward highway corridors (NH-7 / Badrinath road) and towns (Joshimath, Tharali, Ghat, Raini, Tapovan). Remote high-altitude villages may be under-reported rather than hazard-free. Supplemental check against **NASA Global Landslide Catalog** and **GSI Bhukosh** can enrich this table further if desired.

---

## 2. Terrain & Susceptibility Methodology

Computed directly from the **SRTM 30 m DEM** ([`data/raw/chamoli_dem_30m.tif`](../data/raw/chamoli_dem_30m.tif), `3600 × 3960` px, `0%` voids):

### A. Slope (`40%` weight)
- Central finite differences on meter-scaled axes (`dy ≈ 30.87 m`, latitude-varying `dx ≈ 26.67 m`), saved to `data/raw/chamoli_slope_deg.tif` (git-ignored, `46.86 MB`).
- Chamoli-wide slope stats: **mean `29.8°`**, **max `84.2°`**.
- Per village: `slope_metric = 0.5 × slope_mean_250m_deg + 0.5 × slope_p90_500m_deg` (capturing both local ground slope and looming steep headwalls).
- Normalized linearly over physical range `10° → 0` to `45° → 100` (clipped `[0, 100]`).

### B. Stream Proximity (`30%` weight)
- Block-minimum resampling (`4×`, `~107 × 123 m`, preserving valley floors) → **priority-flood depression filling** → **D8 steepest-descent flow accumulation** (`max drainage = 1,175 km²`).
- Stream thresholds:
  - **Tributary / nala:** `≥ 0.5 km²` drainage (`74,494` cells)
  - **Major river / trunk valley:** `≥ 5.0 km²` drainage (`17,284` cells)
- Euclidean distance transforms in meters:
  - `stream_score = 0.65 × 100·exp(-dist_major_m / 1000) + 0.35 × 100·exp(-dist_trib_m / 450)`

### C. Past Events Nearby (`30%` weight)
- Haversine distance (`km`) to all `19` events in `historical_events.csv`:
  - `weighted_event_exposure = Σ severity_weight × exp(-distance_km / 6.0)`
  - `event_score = 100 × (1 - exp(-weighted_event_exposure / 3.5))`

### D. Final Composite Susceptibility Score (`0–100`)
```text
susceptibility_score = 0.40 × slope_score + 0.30 × stream_score + 0.30 × event_score
```
| Tier | Score Range | Village Count |
| :--- | :--- | ---: |
| `Low` | `0 – 34.9` | `2` |
| `Moderate` | `35 – 54.9` | `15` |
| `High` | `55 – 74.9` | `17` |
| `Very High` | `75 – 100` | `10` |

Top 5 highest-susceptibility settlements: **Vishnuprayag (`92.8`)**, **Govindghat (`86.9`)**, **Ghat / Nandanagar (`84.5`)**, **Suraithota (`80.4`)**, **Langsi (`78.6`)**.  
Lowest 3: **Pokhari (`28.7`)**, **Nauti (`34.8`)**, **Badrinath (`36.8`)**.

---

## 3. Data Quality & Modeling Caveats
- **`CHM019` (`Jhelum`):** Flagged `coord_qa_flag = true` because the approximate Week 1 coordinate (`30.5600, 79.7300`) samples a `3,845 m` ridge rather than the Dhauliganga village corridor (`~2,988 m`). Verify exact center against OpenStreetMap before final presentation.
- **Stream-threshold sensitivity:** On the `~120 m` D8 routing grid, `CHM039` (`Tharali`) sits on a `3.95 km²` tributary cell (`1,213 m` from the `5 km²` major-river cutoff), slightly understating Pindar river proximity compared to `0 m` bank distance; `CHM002` (`Badrinath`) reads `0` events within `10 km` because `EVT002` (`Govindghat–Badrinath`, 2013) is geocoded at Govindghat (`~10–15 km` downstream).
- **Fixed susceptibility vs live risk:** These Week 3 scores **do not change hourly**. In Week 4, they combine with live Open-Meteo rainfall and soil moisture triggers to produce the dynamic `Green / Yellow / Orange / Red` risk forecast matching `schemas/risk_output.schema.json`.

---

## 4. Handoff to Member B (Week 3: Backend & Database)
Member B can seed the SQLite/PostgreSQL `villages` / `susceptibility` table directly from [`data/processed/village_susceptibility.json`](../data/processed/village_susceptibility.json) (all `44` IDs `CHM001`–`CHM044` match `villages.csv`) and serve `GET /api/v1/villages` with real susceptibility scores and plain-language `top_factors`.

## 5. Reproduce & Validate
```powershell
.\.venv\Scripts\Activate.ps1
python src/compute_terrain_and_susceptibility.py
python src/validate_week3.py
```
