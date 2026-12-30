import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest.mock import MagicMock
from urllib.error import URLError

from live_data import weather, fetch_json, refresh_daily, save_json, DataUnavailable


class LiveDataTests(unittest.TestCase):
    def test_network_permission_failure_is_not_reported_as_internet_outage(self):
        for reason in [PermissionError(13,'blocked'),OSError(10013,'blocked')]:
            with self.subTest(reason=reason),patch('live_data.urlopen',side_effect=URLError(reason)) as request:
                with self.assertRaisesRegex(DataUnavailable,'not permitted to open an internet connection'):
                    fetch_json('https://example.test')
                self.assertEqual(request.call_count,1)

    def test_invalid_json_is_distinguished_from_network_failure(self):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'<html>unavailable</html>'
        with patch('live_data.urlopen',return_value=response):
            with self.assertRaisesRegex(DataUnavailable,'invalid JSON'):
                fetch_json('https://example.test')

    def test_failed_refresh_does_not_replace_saved_prices(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'daily_prices.json'
            save_json(path,{'records':[{'crop':'Rice'}],'fetched_at':'2026-12-01T00:00:00+05:30'})
            original=path.read_bytes()
            with patch('live_data.fetch_json',side_effect=DataUnavailable('network blocked')):
                with self.assertRaises(DataUnavailable):refresh_daily(force=True,root=directory)
            self.assertEqual(path.read_bytes(),original)

    def test_weather_archive_keeps_one_row_per_district_timestamp(self):
        payload = {
            'current': {
                'time': '2026-12-16T09:00',
                'temperature_2m': 25.0,
                'relative_humidity_2m': 70,
                'precipitation': 0.0,
                'wind_speed_10m': 4.0
            },
            'current_units': {'temperature_2m': 'C'},
            'daily': {
                'time': ['2026-12-16'],
                'temperature_2m_mean': [25.0],
                'precipitation_sum': [0.0],
                'precipitation_probability_max': [10]
            },
            'daily_units': {}
        }
        with tempfile.TemporaryDirectory() as directory:
            with patch('live_data.fetch_json', return_value=payload):
                first = weather('Udupi', force=True, root=directory)
                weather('Udupi', force=True, root=directory)

            archive = json.loads((Path(directory) / 'weather_observations.json').read_text())

        self.assertEqual(first['source'], 'Open-Meteo')
        self.assertEqual(len(archive), 1)
        self.assertEqual(archive[0]['district'], 'Udupi')
        self.assertEqual(archive[0]['temperature_2m'], 25.0)
        self.assertIn('not station observations', archive[0]['data_kind'])


if __name__ == '__main__':
    unittest.main()
