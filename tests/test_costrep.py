import argparse
import json
import tempfile
import unittest
from pathlib import Path

from costrep.cli import format_table, load_prices, read_usage, run
from costrep.store import UsageRecord, add_usage, open_store, totals


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.conn = open_store(':memory:')

    def tearDown(self):
        self.conn.close()

    def test_add_usage_merges_matching_day_and_model(self):
        add_usage(self.conn, [
            UsageRecord('2024-05-01', 'alpha', 100, 50),
            UsageRecord('2024-05-01', 'alpha', 20, 10),
        ])
        rows = totals(self.conn)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['input_tokens'], 120)
        self.assertEqual(rows[0]['output_tokens'], 60)

    def test_totals_can_start_at_a_day(self):
        add_usage(self.conn, [
            UsageRecord('2024-05-01', 'alpha', 1, 1),
            UsageRecord('2024-05-03', 'beta', 2, 2),
        ])
        rows = totals(self.conn, since='2024-05-02')
        self.assertEqual([row['model'] for row in rows], ['beta'])


class CliTests(unittest.TestCase):
    def test_read_usage_accepts_zulu_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'usage.jsonl'
            payload = json.dumps({'timestamp': '2024-05-01T12:00:00Z', 'model': 'alpha', 'input_tokens': 10, 'output_tokens': 5})
            path.write_text(payload + chr(10), encoding='utf-8')
            records = read_usage(path)
        self.assertEqual(records[0].day, '2024-05-01')
        self.assertEqual(records[0].input_tokens, 10)

    def test_load_prices_defaults_missing_rates_to_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'prices.json'
            payload = json.dumps({'alpha': {'input_per_1k': 0.002}})
            path.write_text(payload + chr(10), encoding='utf-8')
            prices = load_prices(path)
        self.assertEqual(prices['alpha']['input_per_1k'], 0.002)
        self.assertEqual(prices['alpha']['output_per_1k'], 0.0)

    def test_format_table_marks_models_without_prices(self):
        rows = [{'day': '2024-05-01', 'model': 'alpha', 'input_tokens': 1000, 'output_tokens': 500}]
        table = format_table(rows, {})
        self.assertIn('missing', table)
        self.assertIn('total cost: 0.000000', table)

    def test_run_writes_a_report_to_the_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usage = root / 'usage.jsonl'
            prices = root / 'prices.json'
            db = root / 'costs.sqlite3'
            usage_payload = json.dumps({'timestamp': '2024-05-01T12:00:00Z', 'model': 'alpha', 'input_tokens': 1000, 'output_tokens': 500})
            usage.write_text(usage_payload + chr(10), encoding='utf-8')
            price_payload = json.dumps({'alpha': {'input_per_1k': 0.002, 'output_per_1k': 0.006}})
            prices.write_text(price_payload + chr(10), encoding='utf-8')
            args = argparse.Namespace(usage=usage, prices=prices, db=db, since=None, json=True)
            self.assertEqual(run(args), 0)
            self.assertTrue(db.exists())


if __name__ == '__main__':
    unittest.main()
