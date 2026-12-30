"""Send explicitly simulated readings to the local prototype API."""
import argparse
import json
import random
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('--api', default='http://127.0.0.1:8000')
parser.add_argument('--interval', type=float, default=60)
parser.add_argument('--once', action='store_true')
args = parser.parse_args()
villages = json.loads((Path(__file__).resolve().parents[1] / 'frontend/src/data/villages.json').read_text(encoding='utf-8'))
try:
    while True:
        for village in villages:
            payload = {'village_id': village['id'], 'rainfall_mm': round(random.uniform(0, 75), 1),
                       'soil_moisture': round(random.uniform(25, 90), 1),
                       'recorded_at': datetime.now(timezone.utc).isoformat(), 'source': 'simulated'}
            request = urllib.request.Request(args.api.rstrip('/') + '/api/readings',
                                             data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
        print(f'Sent {len(villages)} simulated readings', flush=True)
        if args.once:
            break
        time.sleep(max(1, args.interval))
except KeyboardInterrupt:
    print('Simulator stopped')
