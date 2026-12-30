"""Week 0 environment verification script for Member A (SIH PS 26192).

Usage:
    .venv\\Scripts\\python.exe src/check_env.py
"""

from __future__ import annotations

import importlib
import importlib.metadata
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_DIRS = [
    "data/raw",
    "data/processed",
    "data/replay",
    "docs",
    "schemas",
    "src",
]

REQUIRED_PACKAGES = [
    ("requests", "requests"),
    ("pandas", "pandas"),
    ("numpy", "numpy"),
    ("rasterio", "rasterio"),
    ("scikit-learn", "sklearn"),
    ("xgboost", "xgboost"),
    ("jsonschema", "jsonschema"),
]


def main() -> int:
    ok = True
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")

    # Check if running inside .venv
    expected_venv = ROOT / ".venv"
    in_venv = sys.prefix != sys.base_prefix
    print(f"Virtual environment active: {in_venv}")
    if expected_venv.exists() and not in_venv:
        print(f"  [WARN] Not using project .venv ({expected_venv}).")

    print("\nChecking Week 0 folder structure:")
    for rel in REQUIRED_DIRS:
        path = ROOT / rel
        exists = path.is_dir()
        status = "OK" if exists else "MISSING"
        print(f"  [{status}] {rel}/")
        if not exists:
            ok = False

    print("\nChecking Member A Python packages:")
    for dist_name, import_name in REQUIRED_PACKAGES:
        try:
            importlib.import_module(import_name)
            version = importlib.metadata.version(dist_name)
            print(f"  [OK] {dist_name} == {version}")
        except Exception as exc:
            print(f"  [MISSING] {dist_name} ({exc})")
            ok = False

    # Validate Week 1 mock JSON against formal Draft 2020-12 JSON Schema
    schema_path = ROOT / "schemas" / "risk_output.schema.json"
    sample_path = ROOT / "data" / "processed" / "sample_risk_output.json"
    if schema_path.exists() and sample_path.exists():
        print("\nChecking Week 1 JSON Schema validation:")
        try:
            from jsonschema import Draft202012Validator, FormatChecker

            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            sample = json.loads(sample_path.read_text(encoding="utf-8"))
            validator = Draft202012Validator(schema, format_checker=FormatChecker())
            errors = list(validator.iter_errors(sample))
            if errors:
                print(f"  [FAIL] {len(errors)} schema error(s):")
                for err in errors[:5]:
                    print(f"    - {list(err.path)}: {err.message}")
                ok = False
            else:
                print("  [OK] sample_risk_output.json conforms to risk_output.schema.json")
        except ImportError:
            print("  [SKIP] jsonschema not installed.")

    print("\nWeek 0 environment check:", "PASSED" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
