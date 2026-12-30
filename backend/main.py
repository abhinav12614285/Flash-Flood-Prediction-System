"""Local prototype API for the flood risk dashboard."""
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import store
from .delivery import deliver

log = logging.getLogger(__name__)
Score = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]


class RiskUpdate(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    score: Score
    top_reasons: list[str] = Field(min_length=1, max_length=8)
    forecast_time: datetime
    rainfall_mm: float | None = Field(default=None, ge=0)
    soil_moisture: float | None = Field(default=None, ge=0, le=100)
    source: Literal['simulated', 'model'] = 'model'


class Reading(BaseModel):
    village_id: str
    rainfall_mm: float = Field(ge=0)
    soil_moisture: float = Field(ge=0, le=100)
    recorded_at: datetime
    source: Literal['simulated'] = 'simulated'


def deliver_pending():
    if os.getenv('ENABLE_EXTERNAL_ALERTS') != '1':
        return
    with store.connect() as db:
        pending = list(db.execute("SELECT id, message FROM alerts WHERE delivery='pending'"))
    for item in pending:
        try:
            result = deliver(item['message'])
        except Exception:
            log.warning('Alert %s delivery failed; will retry', item['id'])
            continue
        with store.connect() as db:
            db.execute('UPDATE alerts SET delivery=? WHERE id=?', (result, item['id']))


@asynccontextmanager
async def lifespan(app):
    store.initialize()
    scheduler = BackgroundScheduler(timezone='UTC')
    scheduler.add_job(deliver_pending, 'interval', minutes=1, max_instances=1)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title='FloodWatch prototype API', lifespan=lifespan)


@app.get('/api/status')
def status():
    return {'status': 'running', 'prototype': True, 'updated_at': store.now(), 'village_count': len(store.villages())}


@app.get('/api/villages')
def get_villages():
    return store.villages()


@app.post('/api/risks')
def update_risk(update: RiskUpdate):
    row = update.model_dump(mode='json')
    row['risk_level'] = store.level_for(update.score)
    with store.connect() as db:
        old = db.execute('SELECT risk_level FROM villages WHERE id=?', (update.id,)).fetchone()
        store.save_village(db, row)
        rank = {'Green': 0, 'Yellow': 1, 'Orange': 2, 'Red': 3}
        if rank[row['risk_level']] >= 2 and (not old or rank[row['risk_level']] > rank[old['risk_level']]):
            delivery = 'pending' if os.getenv('ENABLE_EXTERNAL_ALERTS') == '1' and update.source == 'model' else 'dashboard only'
            db.execute('INSERT INTO alerts (village_id,risk_level,message,created_at,delivery) VALUES (?,?,?,?,?)',
                       (update.id,row['risk_level'],f"{update.name}: {row['risk_level']} risk. {row['top_reasons'][0]}.",store.now(),delivery))
    return row


@app.get('/api/alerts')
def get_alerts():
    return store.alerts()


@app.post('/api/alerts/{alert_id}/acknowledge')
def acknowledge(alert_id: int):
    with store.connect() as db:
        result = db.execute('UPDATE alerts SET acknowledged=1 WHERE id=?', (alert_id,))
        if not result.rowcount:
            raise HTTPException(404, 'Alert not found')
    return {'acknowledged': True}


@app.get('/api/readings')
def get_readings():
    return store.readings()


@app.post('/api/readings')
def add_reading(reading: Reading):
    with store.connect() as db:
        if not db.execute('SELECT 1 FROM villages WHERE id=?', (reading.village_id,)).fetchone():
            raise HTTPException(404, 'Village not found')
        db.execute('INSERT INTO readings (village_id,rainfall_mm,soil_moisture,recorded_at,source) VALUES (?,?,?,?,?)',
                   (reading.village_id,reading.rainfall_mm,reading.soil_moisture,reading.recorded_at.isoformat(),reading.source))
    return {'stored': True}


dist = Path(__file__).resolve().parent.parent / 'frontend' / 'dist'
if dist.is_dir():
    app.mount('/', StaticFiles(directory=dist, html=True), name='dashboard')
