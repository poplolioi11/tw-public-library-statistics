"""The phase2 frozen scope admits only complete, explicitly verified additions."""
import copy
import unittest
from pathlib import Path
import record_io
from check_phase2_cases import accepted_extension_scope
from phase2_engine import period_info

ROOT=Path(__file__).resolve().parents[1]


class Phase2ExtensionScope(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows={}
        for name in (
            'derived/discovered_20261028_observations.jsonl',
            'derived/ncl94_statistics_observations.jsonl',
            'derived/moe_library_ods_observations.jsonl',
            'derived/ncl_early_statistics_observations.jsonl',
            'derived/ncl_reading_2025_observations.jsonl',
            'derived/dgbas_yearbook_114_observations.jsonl',
            'derived/ncl_early_1985_observations.jsonl',
            'derived/ncl_early_89_observations.jsonl',
            'derived/nlpi_ebook_202611_observations.jsonl',
            'derived/tainan_library_2025_observations.jsonl',
            'derived/taichung_library_202609_observations.jsonl',
            'derived/nlpi_circulation_2013_2024_observations.jsonl',
        ):
            cls.rows.update({row['observation_id']:row for row in record_io.rows(ROOT,name)})

    def changed(self,document):
        rows=dict(self.rows)
        identifier=next(key for key,row in rows.items() if row['component_source_id']==document)
        rows[identifier]=copy.deepcopy(rows[identifier])
        return rows,identifier

    def test_old_and_new_complete_sources_have_distinct_scope(self):
        report=accepted_extension_scope(ROOT,self.rows)
        self.assertEqual(report['legacy_extension']['canonical_observations_checked'],20358)
        self.assertEqual(report['additional_batches']['ncl-ed94-statistics']['canonical_observations_checked'],24)
        self.assertEqual(
            {key: item['canonical_observations_checked'] for key,item in report['additional_batches'].items()},
            {'ncl-ed94-statistics':24, 'moe-library-ods':18632, 'ncl-ed90-statistics':23,
             'ncl-ed92-statistics':24, 'ncl-ed93-statistics':24, 'ncl-reading-2025-report':39,
             'dgbas-yearbook-114':312, 'ncl-ed2-public-libraries-1985':8, 'ncl-ed89-public-libraries':402,
             'nlpi-ebook-members-202611':3564,'tainan-library-2025-collection':235,'tainan-library-2025-circulation':141,
             'taichung-library-202609':96,'nlpi-circulation-2013-2024':216},
        )
        self.assertEqual(report['accepted_records'],44098)

    def test_ebook_report_keeps_month_cumulative_and_subtotal_separate(self):
        expected = {
            '115年11月(當月)': ('monthly_source_statistic', 11),
            '累計至115.11': ('source_cumulative_cutoff_month', 11),
            '115年度總計': ('source_year_total_cutoff_unconfirmed', None),
            '累計至115年本月最新': ('source_latest_cumulative_cutoff_unconfirmed', None),
        }
        for label, period in expected.items():
            row = next(r for r in self.rows.values()
                       if r['component_source_id'] == 'nlpi-ebook-members-202611' and r['period_raw'] == label)
            found = period_info(row, 'canonical', {'reviewed_original': True})
            self.assertEqual((found['period_kind'], found['comparison_month']), period)

    def test_missing_workbook_quantity_is_not_accepted(self):
        rows,key=self.changed('moe-library-ods');del rows[key]
        with self.assertRaisesRegex(ValueError,'Incomplete formal observation set: moe-library-ods'):
            accepted_extension_scope(ROOT,rows)

    def test_unknown_source_is_not_accepted_by_prefix(self):
        rows,key=self.changed('ncl-ed94-statistics');rows[key]['component_source_id']='unknown-source'
        with self.assertRaisesRegex(ValueError,'unreviewed or rights-held'):
            accepted_extension_scope(ROOT,rows)

    def test_changed_new_value_is_not_accepted(self):
        rows,key=self.changed('ncl-ed94-statistics');rows[key]['value']+=1
        with self.assertRaisesRegex(ValueError,'statistical or provenance fields differ'):
            accepted_extension_scope(ROOT,rows)

    def test_missing_new_quantity_is_not_accepted(self):
        rows,key=self.changed('ncl-ed94-statistics');del rows[key]
        with self.assertRaisesRegex(ValueError,'observation set differs'):
            accepted_extension_scope(ROOT,rows)

    def test_missing_legacy_quantity_is_not_accepted(self):
        rows,key=self.changed('ntpc-cultural-2015');del rows[key]
        with self.assertRaisesRegex(ValueError,'formal observation missing from canonical'):
            accepted_extension_scope(ROOT,rows)


if __name__=='__main__':unittest.main()
