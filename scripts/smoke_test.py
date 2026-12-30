"""Run a disposable local API instance and check its main workflows."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:18743'


def request(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=3) as response:
        return json.load(response)


with tempfile.TemporaryDirectory() as temp:
    env = dict(os.environ, FLOOD_DB_PATH=str(Path(temp) / 'smoke.sqlite3'), ENABLE_EXTERNAL_ALERTS='0')
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '18743'],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    try:
        for _ in range(100):
            try:
                status = request('/api/status')
                break
            except (OSError, urllib.error.URLError):
                if proc.poll() is not None:
                    raise RuntimeError('API exited during startup')
                time.sleep(0.1)
        else:
            raise RuntimeError('API did not start')
        assert status['village_count'] == 24
        assert len(request('/api/villages')) == 24
        before = len(request('/api/alerts'))
        update = {'id': 'SMOKE', 'name': 'Demo village', 'lat': 30.4, 'lon': 79.4, 'score': 90,
                  'top_reasons': ['Simulated heavy rain'], 'forecast_time': '2026-12-28T06:00:00Z', 'source': 'simulated'}
        assert request('/api/risks', update)['risk_level'] == 'Red'
        alerts = request('/api/alerts')
        assert len(alerts) == before + 1
        request(f"/api/alerts/{alerts[0]['id']}/acknowledge", {})
        assert request('/api/alerts')[0]['acknowledged'] == 1
        subprocess.run([sys.executable, 'scripts/simulate_sensors.py', '--api', BASE, '--once'], cwd=ROOT, check=True)
        assert len(request('/api/readings')) == 24
        print('API smoke test passed: forecasts, escalation, acknowledgment and 24 simulated readings.')
    finally:
        proc.terminate()
        proc.wait(timeout=10)
