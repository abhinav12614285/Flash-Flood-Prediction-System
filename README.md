# FloodWatch

Member B’s application prototype for the flash flood prediction blueprint. It provides a full-width village risk map with an integrated monitoring panel, alert inbox, forecast feed, SQLite storage, and a simulated sensor sender.

## Run locally

This workspace already has frontend dependencies and a portable Python runtime under `.tools/python/`. To open the built dashboard here, run the following from the project root.

```powershell
npm run build --prefix frontend
& .\.tools\python\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The portable runtime is local to this workspace. For a fresh checkout, use the standard setup below.

### Standard development setup

Install Python 3.11+ and Node.js 20.19+ or 22.12+.

From the project root, create a Python environment and install dependencies.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm install --prefix frontend
```

Start the API in one terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Start the dashboard in another terminal.

```powershell
npm run dev --prefix frontend
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). API documentation is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). The database is created automatically in `backend/data/`.

For a single-server build, run `npm run build --prefix frontend` before starting Uvicorn. The API then serves the built dashboard at port 8000.

## Try the simulator

With the API running, send one batch of simulated readings.

```powershell
.\.venv\Scripts\python.exe scripts/simulate_sensors.py --once
```

Open **Data feed** and refresh to see the readings. Omit `--once` to send batches every 60 seconds. Use `--interval 30` to change the interval. Readings are stored separately from forecasts. Member A’s model supplies forecast scores.

## Member A integration

Post each village forecast to `POST /api/risks`. The API derives the risk level from the score and stores the latest record. Example JSON follows.

```json
{
  "id": "CH-001",
  "name": "Joshimath",
  "lat": 30.556,
  "lon": 79.564,
  "score": 85,
  "top_reasons": ["Heavy forecast rainfall", "Steep nearby slopes"],
  "forecast_time": "2026-12-28T06:00:00Z",
  "rainfall_mm": 72,
  "soil_moisture": 75,
  "source": "model"
}
```

Use `source: "simulated"` for synthetic forecasts. Current prototype thresholds are Green below 40, Yellow 40–59, Orange 60–79, and Red 80–100. Agree on the final thresholds and village IDs with Member A. Orange or Red escalations create an alert. Reposting the same level does not create another alert.

Available endpoints include `GET /api/villages`, `GET /api/alerts`, `POST /api/alerts/{id}/acknowledge`, `GET /api/readings`, and `POST /api/readings`.

## Optional alert delivery

Alerts are dashboard-only by default. To enable delivery for new model-sourced escalations, set `ENABLE_EXTERNAL_ALERTS=1` and configure either `TELEGRAM_BOT_TOKEN` with `TELEGRAM_CHAT_ID`, or `SMTP_HOST`, `SMTP_PORT`, `ALERT_FROM`, and `ALERT_TO`. If your SMTP server requires credentials, also set `SMTP_USER` and `SMTP_PASSWORD`. The background job checks pending alerts every minute. Simulated and seeded alerts are never sent externally. Keep credentials in your local environment and out of source files.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
.\.venv\Scripts\python.exe scripts/smoke_test.py
npm run build --prefix frontend
```

## Prototype limitations

The 24 starting locations, coordinates, forecasts, and reasons are illustrative examples. The default satellite basemap uses Esri World Imagery with optional place labels. The street basemap uses OpenStreetMap. Both require internet access. Imagery resolution and age vary by location. Forecast data is static until the API receives updates. This application has no validated flood model and must not be used for public warnings without official validation.

The map also offers rainfall and soil-moisture point layers and a rainfall bulletin. Display bands are prototype categories. Rainfall accumulation periods depend on the upstream forecast source.
