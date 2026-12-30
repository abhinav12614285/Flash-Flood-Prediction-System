# API & Data Contract (Member A ↔ Member B)

This document locks the shared JSON format in **Week 1** so Member A (data & model) and Member B (backend, map dashboard & alerts) can work in parallel without blocking each other.

The formal machine-readable schema lives in [`schemas/risk_output.schema.json`](../schemas/risk_output.schema.json).

---

## 1. Per-Village Risk Object

Every village entry returned by the model and served by FastAPI uses these exact 7 fields:

| Field | Type | Description | Example |
| :--- | :--- | :--- | :--- |
| `id` | `string` | Unique ID matching `villages.csv` (`CHM001`–`CHM044`) | `"CHM015"` |
| `name` | `string` | Official/common village name | `"Raini"` |
| `location` | `object` | `{ "lat": number, "lon": number }` in WGS84 decimal degrees | `{ "lat": 30.486, "lon": 79.693 }` |
| `risk_level` | `string` | One of `"Green"`, `"Yellow"`, `"Orange"`, `"Red"` | `"Orange"` |
| `score` | `number` | Normalized risk score (`0` to `100`) | `72.5` |
| `top_reasons` | `string[]` | 1–5 short plain-language reasons explaining the alert | `["Heavy 3h rain", "Wet soil", "Steep slope near river"]` |
| `time_of_forecast` | `string` | ISO-8601 UTC timestamp of the forecast | `"2026-12-29T06:00:00Z"` |

---

## 2. Suggested Risk Level Thresholds (Aligned for Dashboard Colors & Alerts)

| Risk Level | Score Range | Map Color | Alert Action (Member B) |
| :--- | :--- | :--- | :--- |
| `Green` | `0 – 29` | `#2E7D32` | No alert (normal) |
| `Yellow` | `30 – 54` | `#F9A825` | Watch status on dashboard only |
| `Orange` | `55 – 74` | `#EF6C00` | Send Telegram / email warning + `top_reasons` |
| `Red` | `75 – 100` | `#C62828` | Send urgent Telegram / email alert + `top_reasons` |

*(Thresholds will be calibrated against published rainfall thresholds and past Chamoli events in Weeks 4–7.)*

---

## 3. Envelope Payload Format

Member A outputs (and `GET /api/v1/risk/latest` returns) this wrapper object:

```json
{
  "district": "Chamoli, Uttarakhand",
  "generated_at": "2026-12-29T06:00:00Z",
  "forecast_window_hours": 12,
  "model_type": "dummy",
  "is_dummy_data": true,
  "simulated_sensors_used": false,
  "villages": [
    {
      "id": "CHM015",
      "name": "Raini",
      "location": { "lat": 30.486, "lon": 79.693 },
      "risk_level": "Orange",
      "score": 68.0,
      "top_reasons": [
        "DUMMY DATA: Simulated heavy 3h rainfall",
        "Steep slope near Rishiganga-Dhauliganga confluence"
      ],
      "time_of_forecast": "2026-12-29T06:00:00Z"
    }
  ]
}
```

---

## 4. Planned Backend Endpoints (for Member B)

| Endpoint | Purpose |
| :--- | :--- |
| `GET /api/v1/villages` | Returns static list from `data/processed/villages.csv` (+ susceptibility scores from Week 3) |
| `GET /api/v1/risk/latest` | Returns the latest risk payload (dummy in Week 2, live rule-based in Week 4) |
| `GET /api/v1/risk/{village_id}` | Returns risk details + recent history for one village |
| `POST /api/v1/sensors/reading` | Receives simulated rain/soil moisture readings from Member B's simulator script |
| `GET /api/v1/health` | Health check (`model_type`, `last_updated`, `is_dummy_data`) |

---

## 5. Week 2 Handoff Note
Member B can immediately load [`data/processed/sample_risk_output.json`](../data/processed/sample_risk_output.json) into the React + Leaflet map to render all 44 Chamoli villages with color-coded markers and reason popups before real weather data arrives.
