"""SQLite storage for village forecasts, readings and alert delivery."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get('FLOOD_DB_PATH', ROOT / 'backend' / 'data' / 'flood.sqlite3'))


def now():
    return datetime.now(timezone.utc).isoformat()


def level_for(score):
    return 'Red' if score >= 80 else 'Orange' if score >= 60 else 'Yellow' if score >= 40 else 'Green'


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS villages (
          id TEXT PRIMARY KEY, name TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL,
          score REAL NOT NULL, risk_level TEXT NOT NULL, top_reasons TEXT NOT NULL,
          forecast_time TEXT NOT NULL, rainfall_mm REAL, soil_moisture REAL, source TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS alerts (
          id INTEGER PRIMARY KEY AUTOINCREMENT, village_id TEXT NOT NULL, risk_level TEXT NOT NULL,
          message TEXT NOT NULL, created_at TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0,
          delivery TEXT NOT NULL DEFAULT 'demo'
        );
        CREATE TABLE IF NOT EXISTS readings (
          id INTEGER PRIMARY KEY AUTOINCREMENT, village_id TEXT NOT NULL, rainfall_mm REAL NOT NULL,
          soil_moisture REAL NOT NULL, recorded_at TEXT NOT NULL, source TEXT NOT NULL
        );
        ''')
        if db.execute('SELECT COUNT(*) FROM villages').fetchone()[0] == 0:
            rows = json.loads((ROOT / 'frontend/src/data/villages.json').read_text(encoding='utf-8'))
            for row in rows:
                save_village(db, row)
            for row in sorted(rows, key=lambda v: -v['score'])[:4]:
                db.execute('INSERT INTO alerts (village_id,risk_level,message,created_at,delivery) VALUES (?,?,?,?,?)',
                           (row['id'], row['risk_level'], f"{row['name']}: {row['risk_level']} risk. {row['top_reasons'][0]}.", now(), 'demo'))


def save_village(db, row):
    db.execute('''INSERT INTO villages (id,name,lat,lon,score,risk_level,top_reasons,forecast_time,rainfall_mm,soil_moisture,source)
      VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,lat=excluded.lat,
      lon=excluded.lon,score=excluded.score,risk_level=excluded.risk_level,top_reasons=excluded.top_reasons,
      forecast_time=excluded.forecast_time,rainfall_mm=excluded.rainfall_mm,soil_moisture=excluded.soil_moisture,source=excluded.source''',
      (row['id'],row['name'],row['lat'],row['lon'],row['score'],row['risk_level'],json.dumps(row['top_reasons']),
       row['forecast_time'],row.get('rainfall_mm'),row.get('soil_moisture'),row['source']))


def villages():
    with connect() as db:
        rows = [dict(r) for r in db.execute('SELECT * FROM villages ORDER BY score DESC')]
    for row in rows:
        row['top_reasons'] = json.loads(row['top_reasons'])
    return rows


def alerts():
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT a.*, v.name AS village_name FROM alerts a LEFT JOIN villages v ON v.id=a.village_id ORDER BY a.id DESC LIMIT 200')]


def readings():
    with connect() as db:
        return [dict(r) for r in db.execute('SELECT r.*, v.name AS village_name FROM readings r LEFT JOIN villages v ON v.id=r.village_id ORDER BY r.id DESC LIMIT 200')]
