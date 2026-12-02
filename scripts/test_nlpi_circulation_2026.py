"""Check the complete source-bound NLPI circulation cohort, offline."""
import csv
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import unittest

import build_nlpi_circulation_2026 as source
import record_io
from validate_publication import validate_value_semantics

ROOT = Path(__file__).resolve().parents[1]


class CirculationSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells = list(record_io.rows(ROOT, str(source.RAW / 'source_cells.jsonl')))
        cls.rows = list(record_io.rows(ROOT, f'derived/{source.BATCH}_observations.jsonl'))

    def test_each_original_cell_has_a_unique_coordinate_and_transform(self):
        self.assertEqual(len(self.cells), 216)
        self.assertEqual(len(self.rows), 216)
        self.assertEqual([(c['source_row'], c['source_column']) for c in self.cells],
                         [(row, column) for row in range(1, 13) for column in range(2, 20)])
        self.assertEqual(len({r['observation_id'] for r in self.rows}), 216)
        for cell, row in zip(self.cells, self.rows):
            label = cell['column_label_raw']
            self.assertEqual(row['source_locator'], f"/opendata/items/item[{cell['source_row']}]/{label}")
            self.assertEqual(row['source_sha256'], source.SHA256)
            self.assertEqual(row['source_version_id'], f'{source.DOCUMENT}@sha256:{source.SHA256}')
            self.assertEqual(row['source_url'], source.URL)
            self.assertEqual(row['source_page_url'], source.CATALOG)
            self.assertEqual(row['raw_value'], cell['value_raw'])
            self.assertEqual(row['source_field'], label)
            self.assertEqual(row['data_year'], 2012 + cell['source_row'])
            self.assertEqual(row['geography'], source.AGENCY)
            self.assertEqual(row['population_scope'], cell['population_scope'])
            self.assertEqual(row['value_status'], cell['value_status'])
            if cell['value_raw'] == '-':
                self.assertIsNone(row['value'])
                self.assertEqual(row['value_status'], 'source_marker')
            else:
                self.assertEqual(Decimal(str(row['value'])), Decimal(cell['value_raw']))
            validate_value_semantics(row, row['observation_id'])
        self.assertEqual(
            [(r['data_year'], r['indicator'], r['raw_value'], r['value'])
             for r in self.rows if isinstance(r['value'], float)],
            [(2016, '入館人數', '2168239.5', 2168239.5)])
        markers = [r for r in self.rows if r['value_status'] == 'source_marker']
        self.assertEqual(len(markers), 12)
        self.assertEqual({r['data_year'] for r in markers}, {2013, 2014, 2015})
        mixed = [r for r in self.rows if r['indicator'] == '借閱冊數總計']
        self.assertEqual(len(mixed), 12)
        self.assertTrue(all(r['unit'] is None and r['unit_raw'] == '冊數' for r in mixed))

    def test_csv_and_evidence_cover_every_cell_and_retain_receipts(self):
        with (ROOT / f'derived/{source.BATCH}_long.csv').open(encoding='utf-8-sig', newline='') as stream:
            exported = list(csv.DictReader(stream))
        self.assertEqual(len(exported), 216)
        self.assertEqual(
            [(r['observation_id'], r['raw_value'], r['source_sha256'], r['source_locator'], r['source_download_url'])
             for r in exported],
            [(r['observation_id'], r['raw_value'], r['source_sha256'], r['source_locator'], r['source_url'])
             for r in self.rows])
        directory = ROOT / source.RAW
        receipt = json.loads((directory / 'verification.json').read_text())
        self.assertEqual(receipt['original_grid_sha256'], source.GRID_SHA256)
        self.assertFalse(receipt['human_double_collation_completed'])
        checks = receipt['original_totals_arithmetic_checks'].values()
        self.assertEqual(sum(item['matched'] for item in checks), 45)
        self.assertEqual(sum(len(item['skipped_due_to_source_marker']) for item in checks), 3)
        self.assertFalse(any(item['discrepancies'] for item in checks))
        card, = json.loads((directory / 'definition-evidence.json').read_text())['source_cards']
        self.assertEqual(set(card['observation_ids']), {r['observation_id'] for r in self.rows})
        self.assertFalse(card['human_review_completed'])
        self.assertFalse(card['human_double_collation_completed'])

    def test_original_grid_roundtrip_when_official_xml_is_present(self):
        path = ROOT / source.SOURCE
        if not path.is_file():
            self.skipTest('Full official XML is obtained independently of the public bundle')
        body = path.read_bytes()
        self.assertEqual(hashlib.sha256(body).hexdigest(), source.SHA256)
        grid = source.read_grid(body)
        for cell in self.cells:
            tag, text = grid[cell['source_row'] - 1][cell['source_column'] - 1]
            self.assertEqual((tag, text), (cell['column_label_raw'], cell['value_raw']))


if __name__ == '__main__':
    unittest.main()
