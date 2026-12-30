import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backend import store
from backend.main import RiskUpdate, Reading, update_risk, add_reading, acknowledge


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_path = store.DB_PATH
        store.DB_PATH = Path(self.temp.name) / 'test.sqlite3'
        store.initialize()

    def tearDown(self):
        store.DB_PATH = self.original_path
        self.temp.cleanup()

    def test_seed_and_levels(self):
        self.assertEqual(len(store.villages()), 24)
        self.assertEqual([store.level_for(n) for n in (0, 40, 60, 80, 100)],
                         ['Green', 'Yellow', 'Orange', 'Red', 'Red'])

    def test_risk_escalation_and_acknowledgment(self):
        data = RiskUpdate(id='TEST', name='Example', lat=30.4, lon=79.4, score=85,
                          top_reasons=['Heavy rain'], forecast_time=datetime.now(timezone.utc))
        initial = len(store.alerts())
        self.assertEqual(update_risk(data)['risk_level'], 'Red')
        self.assertEqual(len(store.alerts()), initial + 1)
        update_risk(data)
        self.assertEqual(len(store.alerts()), initial + 1)
        alert_id = store.alerts()[0]['id']
        acknowledge(alert_id)
        self.assertEqual(store.alerts()[0]['acknowledged'], 1)

    def test_simulated_reading(self):
        add_reading(Reading(village_id='CH-001', rainfall_mm=24, soil_moisture=65,
                            recorded_at=datetime.now(timezone.utc)))
        self.assertEqual(store.readings()[0]['rainfall_mm'], 24)


if __name__ == '__main__':
    unittest.main()
