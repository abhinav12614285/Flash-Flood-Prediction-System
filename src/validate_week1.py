"""Week 1 setup helper and validator for Member A (SIH PS 26192).

Commands:
    python src/validate_week1.py             # Validate villages.csv and sample_risk_output.json
    python src/validate_week1.py --gen-mock  # Regenerate sample_risk_output.json from villages.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VILLAGES_CSV = ROOT / "data" / "processed" / "villages.csv"
SAMPLE_JSON = ROOT / "data" / "processed" / "sample_risk_output.json"

CHAMOLI_BOUNDS = {"lat_min": 29.9, "lat_max": 31.1, "lon_min": 79.0, "lon_max": 80.1}
ID_PATTERN = re.compile(r"^CHM\d{3}$")
REQUIRED_CSV_COLUMNS = [
    "id",
    "name",
    "block_tehsil",
    "river_valley",
    "settlement_type",
    "latitude",
    "longitude",
    "notes",
]
REQUIRED_VILLAGE_KEYS = {
    "id",
    "name",
    "location",
    "risk_level",
    "score",
    "top_reasons",
    "time_of_forecast",
}
VALID_RISK_LEVELS = {"Green", "Yellow", "Orange", "Red"}
VALID_MODEL_TYPES = {"dummy", "rule_based", "ml_rf", "ml_xgboost", "hybrid"}


def score_to_risk_level(score: float) -> str:
    if score >= 75:
        return "Red"
    if score >= 55:
        return "Orange"
    if score >= 30:
        return "Yellow"
    return "Green"


def parse_iso_utc(ts: str) -> bool:
    if not isinstance(ts, str):
        return False
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except ValueError:
        return False


def load_and_validate_villages() -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    if not VILLAGES_CSV.exists():
        return [], [f"Missing file: {VILLAGES_CSV}"]

    with VILLAGES_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_CSV_COLUMNS:
            errors.append(
                f"CSV columns mismatch. Expected {REQUIRED_CSV_COLUMNS}, got {reader.fieldnames}"
            )
            return [], errors
        rows = list(reader)

    if not (20 <= len(rows) <= 50):
        errors.append(f"Village count {len(rows)} is outside blueprint scope (20-50).")

    seen_ids: set[str] = set()
    seen_coords: set[tuple[float, float]] = set()
    for idx, row in enumerate(rows, start=2):
        vid = row["id"].strip()
        if not ID_PATTERN.match(vid):
            errors.append(f"Line {idx}: invalid id '{vid}' (expected CHM###).")
        if vid in seen_ids:
            errors.append(f"Line {idx}: duplicate id '{vid}'.")
        seen_ids.add(vid)

        if not row["name"].strip():
            errors.append(f"Line {idx}: empty village name.")

        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
        except ValueError:
            errors.append(f"Line {idx} ({vid}): non-numeric coordinates.")
            continue

        if not (CHAMOLI_BOUNDS["lat_min"] <= lat <= CHAMOLI_BOUNDS["lat_max"]):
            errors.append(f"Line {idx} ({vid}): latitude {lat} outside Chamoli bounds.")
        if not (CHAMOLI_BOUNDS["lon_min"] <= lon <= CHAMOLI_BOUNDS["lon_max"]):
            errors.append(f"Line {idx} ({vid}): longitude {lon} outside Chamoli bounds.")

        coord_key = (round(lat, 4), round(lon, 4))
        if coord_key in seen_coords:
            errors.append(f"Line {idx} ({vid}): duplicate coordinate {coord_key}.")
        seen_coords.add(coord_key)

    return rows, errors


def generate_mock_payload(rows: list[dict]) -> dict:
    """Create a deterministic Week 1/2 dummy payload for Member B's map dashboard."""
    now_iso = "2026-12-29T06:00:00Z"

    # Deterministic mock scores so Member B can test Green/Yellow/Orange/Red colors right away
    demo_scores = {
        "CHM015": (82.0, ["DUMMY DATA: Simulated extreme 3h rain", "Rishiganga-Dhauliganga confluence", "Steep valley slope"]),
        "CHM014": (76.5, ["DUMMY DATA: Simulated heavy 3h rain", "Downstream of Raini confluence", "Saturated soil moisture"]),
        "CHM005": (69.0, ["DUMMY DATA: Heavy 24h rain forecast", "Known landslide-prone slope"]),
        "CHM023": (64.0, ["DUMMY DATA: Heavy 24h rain", "Active Tangni debris-flow zone"]),
        "CHM024": (61.5, ["DUMMY DATA: Moderate-heavy rain on wet soil", "Active Pakhi landslide corridor"]),
        "CHM010": (58.0, ["DUMMY DATA: Rising 24h rainfall", "Steep slope and subsidence sensitivity"]),
        "CHM008": (56.0, ["DUMMY DATA: High tributary runoff forecast", "River confluence location"]),
        "CHM039": (49.0, ["DUMMY DATA: Steady rainfall over Pindar valley", "Moderate soil moisture"]),
        "CHM031": (45.5, ["DUMMY DATA: Moderate rain forecast", "Alaknanda-Nandakini confluence"]),
        "CHM036": (42.0, ["DUMMY DATA: Moderate rain forecast", "Alaknanda-Pindar confluence"]),
        "CHM027": (38.0, ["DUMMY DATA: Light-moderate 24h rain", "Narrow tributary valley"]),
        "CHM032": (34.5, ["DUMMY DATA: Forecast showers in Nandakini valley"]),
        "CHM025": (31.0, ["DUMMY DATA: Light rain with moderate soil moisture"]),
    }

    villages_out = []
    for i, row in enumerate(rows):
        vid = row["id"].strip()
        if vid in demo_scores:
            score, reasons = demo_scores[vid]
        else:
            score = round(8.0 + (i * 7) % 21, 1)
            reasons = ["DUMMY DATA: Low simulated rainfall", "Baseline watch only"]

        villages_out.append(
            {
                "id": vid,
                "name": row["name"].strip(),
                "location": {
                    "lat": round(float(row["latitude"]), 4),
                    "lon": round(float(row["longitude"]), 4),
                },
                "risk_level": score_to_risk_level(score),
                "score": score,
                "top_reasons": reasons,
                "time_of_forecast": now_iso,
            }
        )

    return {
        "district": "Chamoli, Uttarakhand",
        "generated_at": now_iso,
        "forecast_window_hours": 12,
        "model_type": "dummy",
        "is_dummy_data": True,
        "simulated_sensors_used": False,
        "villages": villages_out,
    }


def validate_sample_json(rows: list[dict]) -> list[str]:
    errors: list[str] = []
    if not SAMPLE_JSON.exists():
        return [f"Missing file: {SAMPLE_JSON}"]

    payload = json.loads(SAMPLE_JSON.read_text(encoding="utf-8"))
    expected_top = {
        "district",
        "generated_at",
        "forecast_window_hours",
        "model_type",
        "is_dummy_data",
        "villages",
    }
    allowed_top = expected_top | {"simulated_sensors_used"}

    missing_top = expected_top - set(payload.keys())
    extra_top = set(payload.keys()) - allowed_top
    if missing_top:
        errors.append(f"Payload missing keys: {sorted(missing_top)}")
    if extra_top:
        errors.append(f"Payload has unexpected keys: {sorted(extra_top)}")

    if payload.get("district") != "Chamoli, Uttarakhand":
        errors.append(f"Unexpected district: {payload.get('district')}")
    if not parse_iso_utc(payload.get("generated_at")):
        errors.append("Invalid generated_at ISO-8601 UTC timestamp.")
    fw = payload.get("forecast_window_hours")
    if not isinstance(fw, int) or not (6 <= fw <= 24):
        errors.append(f"forecast_window_hours must be integer 6-24, got {fw}.")
    if payload.get("model_type") not in VALID_MODEL_TYPES:
        errors.append(f"Invalid model_type: {payload.get('model_type')}")
    if not isinstance(payload.get("is_dummy_data"), bool):
        errors.append("is_dummy_data must be boolean.")

    csv_ids = {r["id"].strip() for r in rows}
    villages = payload.get("villages", [])
    if not isinstance(villages, list) or not (20 <= len(villages) <= 50):
        errors.append(f"Payload villages must be a list of 20-50 entries, got {len(villages)}.")
        return errors

    payload_ids: set[str] = set()
    for v in villages:
        vid = v.get("id", "<missing>")
        if set(v.keys()) != REQUIRED_VILLAGE_KEYS:
            errors.append(f"{vid}: keys mismatch {sorted(v.keys())}")
            continue
        payload_ids.add(vid)

        loc = v["location"]
        if not isinstance(loc, dict) or set(loc.keys()) != {"lat", "lon"}:
            errors.append(f"{vid}: invalid location object {loc}")
        else:
            if not (CHAMOLI_BOUNDS["lat_min"] <= loc["lat"] <= CHAMOLI_BOUNDS["lat_max"]):
                errors.append(f"{vid}: lat out of bounds")
            if not (CHAMOLI_BOUNDS["lon_min"] <= loc["lon"] <= CHAMOLI_BOUNDS["lon_max"]):
                errors.append(f"{vid}: lon out of bounds")

        if v["risk_level"] not in VALID_RISK_LEVELS:
            errors.append(f"{vid}: invalid risk_level '{v['risk_level']}'")
        score = v["score"]
        if not isinstance(score, (int, float)) or not (0 <= score <= 100):
            errors.append(f"{vid}: score {score} out of range 0-100")
        elif score_to_risk_level(score) != v["risk_level"]:
            errors.append(
                f"{vid}: risk_level '{v['risk_level']}' does not match score {score}"
            )

        reasons = v["top_reasons"]
        if (
            not isinstance(reasons, list)
            or not (1 <= len(reasons) <= 5)
            or not all(isinstance(r, str) and len(r.strip()) >= 3 for r in reasons)
        ):
            errors.append(f"{vid}: invalid top_reasons {reasons}")

        if not parse_iso_utc(v["time_of_forecast"]):
            errors.append(f"{vid}: invalid time_of_forecast '{v['time_of_forecast']}'")

    if payload_ids != csv_ids:
        errors.append(
            f"ID mismatch between CSV and JSON. Only in CSV: {sorted(csv_ids - payload_ids)}, "
            f"Only in JSON: {sorted(payload_ids - csv_ids)}"
        )

    return errors


def print_summary(rows: list[dict]) -> None:
    payload = json.loads(SAMPLE_JSON.read_text(encoding="utf-8"))
    by_block = Counter(r["block_tehsil"].strip() for r in rows)
    by_type = Counter(r["settlement_type"].strip() for r in rows)
    by_risk = Counter(v["risk_level"] for v in payload["villages"])

    print(f"District: Chamoli, Uttarakhand")
    print(f"Total settlements in villages.csv: {len(rows)}")
    print(f"By block/tehsil: {dict(sorted(by_block.items()))}")
    print(f"By settlement type: {dict(sorted(by_type.items()))}")
    print(f"Sample JSON risk distribution (DUMMY): {dict(sorted(by_risk.items()))}")
    print(f"Validated at: {datetime.now(timezone.utc).isoformat()}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Week 1 deliverables.")
    parser.add_argument(
        "--gen-mock",
        action="store_true",
        help="Regenerate data/processed/sample_risk_output.json from villages.csv",
    )
    args = parser.parse_args()

    rows, csv_errors = load_and_validate_villages()
    if csv_errors:
        print("CSV validation FAILED:")
        for e in csv_errors:
            print(f"  - {e}")
        return 1

    if args.gen_mock:
        mock = generate_mock_payload(rows)
        SAMPLE_JSON.parent.mkdir(parents=True, exist_ok=True)
        SAMPLE_JSON.write_text(json.dumps(mock, indent=2) + "\n", encoding="utf-8")
        print(f"Generated {SAMPLE_JSON}")

    json_errors = validate_sample_json(rows)
    if json_errors:
        print("Sample JSON validation FAILED:")
        for e in json_errors:
            print(f"  - {e}")
        return 1

    print("Week 1 validation PASSED.")
    print_summary(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
