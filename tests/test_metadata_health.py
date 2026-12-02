"""Metadata failures, absent evidence, and category labels must stay explicit."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from app.appliance_analysis import (
    load_metadata, assess_metadata, rank_listings, metadata_category_label,
    metadata_missing_fields,
)

ROOT = Path(__file__).resolve().parents[1]


class MetadataHealthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'listing.jsonl'
        self.record = dict(parent_asin='A', product_title='Source title', product_type=' Amazon Home ',
                           features=[], description=[], details={})
        self.mapping = dict(source='Documented test source', extraction_date=None,
                            fields={f: f for f in self.record})

    def load(self):
        self.path.write_text(json.dumps(self.record) + '\n')
        self.path.with_suffix('.jsonl.mapping.json').write_text(json.dumps(self.mapping))
        return load_metadata(self.path)

    def test_category_whitespace_and_blank_values_share_filter_representation(self):
        self.assertEqual(self.load()['records'][0]['product_type'], 'Amazon Home')
        self.record['product_type'] = '   '
        self.assertIsNone(self.load()['records'][0]['product_type'])

    def test_date_and_mapping_reject_malformed_provenance(self):
        for value in ('2026-02-30', '2026-1-01', 42):
            self.mapping['extraction_date'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'extraction_date'):
                self.load()
        self.mapping['extraction_date'] = '2026-12-01'
        self.assertEqual(self.load()['extraction_date'], '2026-12-01')
        self.mapping['fields']['extra'] = None
        with self.assertRaisesRegex(ValueError, 'expected exactly'):
            self.load()

    def test_no_listing_text_does_not_create_gap_or_priority_signal(self):
        metadata = self.load()
        assessed = assess_metadata(metadata)
        self.assertTrue(all(a['status'] == 'Manual review needed'
                            for a in assessed['A']['concerns'].values()))
        reviews = pd.DataFrame([dict(parent_asin='A', rating=1, original_row_number=i)
                                for i in range(1, 5)])
        tags = {i: [dict(id='dimensions')] for i in range(1, 5)}
        ranked = rank_listings(reviews, tags, metadata, assessed)[0]
        self.assertEqual(ranked['priority'], 'Not assessable')
        self.assertIsNone(ranked['gap_count'])
        self.assertEqual(ranked['attributes'], [])

    def test_partial_source_content_is_preserved_and_searchable(self):
        self.record['features'] = ['Width: 12 inches']
        metadata = self.load()
        self.assertEqual(metadata['records'][0]['features'], self.record['features'])
        self.assertEqual(metadata_missing_fields(metadata['records'][0]), ['description', 'details'])
        self.assertEqual(assess_metadata(metadata)['A']['concerns']['dimensions']['status'],
                         'Available evidence')
        self.assertEqual(metadata_category_label(metadata), 'Product type')
        metadata['mapping']['product_type'] = 'main_category'
        self.assertEqual(metadata_category_label(metadata), 'Source category')

    def test_both_dashboards_explain_category_and_missing_source_content(self):
        for entry in ('new_dashboard.py', 'streamlit_app.py'):
            with self.subTest(entry=entry):
                app = AppTest.from_file(str(ROOT / entry), default_timeout=60).run()
                self.assertFalse(app.exception, [e.message for e in app.exception])
                self.assertEqual(app.selectbox(key='product_type').label, 'Source category')
                self.assertTrue(any('11 listing records have no features' in w.value for w in app.warning))
                if entry == 'new_dashboard.py':
                    # The overall warning belongs in the source disclosure, not the work area.
                    self.assertEqual([w.value for w in app.warning],
                                     [w.value for w in app.get('popover')[0].get('warning')])

    def test_empty_product_retains_a_prominent_warning_in_evidence_view(self):
        from app.dashboard_data import DEFAULT_METADATA
        records = load_metadata(DEFAULT_METADATA)['records']
        parent = next(r['parent_asin'] for r in records if len(metadata_missing_fields(r)) == 3)
        app = AppTest.from_file(str(ROOT / 'new_dashboard.py'), default_timeout=60)
        app.session_state['dashboard_view'] = 'Product Review'
        app.session_state['parent'] = parent
        app.run()
        self.assertFalse(app.exception, [e.message for e in app.exception])
        self.assertTrue(any('This product has no features, description, or details' in w.value
                            for w in app.warning))

    def test_bad_default_metadata_shows_error_instead_of_crashing(self):
        for entry in ('new_dashboard.py', 'streamlit_app.py'):
            with self.subTest(entry=entry), patch('app.appliance_analysis.load_metadata',
                                                 side_effect=ValueError('required sidecar: source, extraction_date, fields')):
                app = AppTest.from_file(str(ROOT / entry), default_timeout=60).run()
                self.assertFalse(app.exception, [e.message for e in app.exception])
                self.assertTrue(any('Default listing information could not be loaded' in e.value
                                    for e in app.error))


if __name__ == '__main__':
    unittest.main()
