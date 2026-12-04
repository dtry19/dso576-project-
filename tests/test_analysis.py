"""Reconciliation and edge cases required by BUILD_SPEC; run with unittest."""
import copy
import hashlib
import json
import tempfile
import unittest
import warnings
from pathlib import Path

import pandas as pd
from app.appliance_analysis import (CONCERNS, load_reviews, validate_records, load_metadata,
    join_reviews_metadata, tag_concerns, assess_metadata, summarize_scope, rank_listings,
    get_listing_evidence, clean_text)
from scripts.build_dashboard import render_dashboard

ROOT = Path(__file__).resolve().parents[1]


class AnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = ROOT / 'dataset/Appliances_sample.jsonl'
        cls.cleaned = ROOT / 'output/Appliances_cleaned.jsonl'
        cls.reviews = load_reviews(cls.cleaned, cls.raw, ROOT / 'output/Appliances_cleaned_50_examples.jsonl')
        cls.first = json.loads(cls.raw.read_text().splitlines()[0])
        cls.tags = tag_concerns(cls.reviews)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def write(self, name, rows):
        p = self.path / name
        p.write_text(''.join(json.dumps(r) + '\n' for r in rows))
        return p

    def metadata(self, records=None, absent=()):
        if records is None:
            records = [dict(parent_asin='p', product_title='Listing title', product_type='Type', features='', description='', details={})]
        p = self.write('metadata.jsonl', records)
        p.with_suffix('.jsonl.mapping.json').write_text(json.dumps(dict(source='Temporary conformance fixture', extraction_date=None,
            fields={f: None if f in absent else f for f in ['parent_asin', 'product_title', 'product_type', 'features', 'description', 'details']})))
        return load_metadata(p)

    def test_actual_source_reconciliation(self):
        r = self.reviews
        self.assertEqual((len(r), r.asin.nunique(), r.parent_asin.nunique(), r.user_id.nunique()), (1000, 870, 829, 625))
        self.assertEqual((int(r.rating.le(2).sum()), int(r.verified_purchase.sum())), (105, 898))
        self.assertEqual((r.date.min().strftime('%Y-%m'), r.date.max().strftime('%Y-%m')), ('2009-09', '2023-03'))
        self.assertEqual(int(r.rating.sum()), 4406)
        self.assertEqual(int(r.helpful_vote.sum()), 1229)

    def test_actual_qa_selection(self):
        qa = pd.read_json(ROOT / 'output/Appliances_cleaned_50_examples.jsonl', lines=True)
        checked = [0, 1, 3, 5, 97]
        expected = sorted(checked + self.reviews.drop(index=checked).sample(n=45, random_state=42).index.tolist())
        self.assertEqual(qa.original_row_number.tolist(), [i + 1 for i in expected])

    def test_default_summary_and_fallback_ranking(self):
        s = summarize_scope(self.reviews, self.tags)
        self.assertEqual((s['reviews'], s['low'], s['parents'], s['low_share']), (1000, 105, 829, .105))
        self.assertEqual(s['ratings'], [105, 47, 848])
        ranked = rank_listings(self.reviews, self.tags)
        self.assertTrue(all(r['priority'] == 'Not assessable' and r['gap_count'] is None for r in ranked))
        self.assertEqual(ranked, sorted(ranked, key=lambda r: (-r['low'], -r['total'], r['parent_asin'])))

    def test_combined_and_empty_scopes(self):
        r = self.reviews
        for scope in [r[r.rating.eq(1) & r.date.dt.year.eq(2020) & r.verified_purchase], r[r.rating.eq(5)], r.iloc[:0]]:
            s = summarize_scope(scope, self.tags)
            self.assertEqual(s['reviews'], len(scope))
            self.assertEqual(sum(s['ratings']), len(scope))
            if not len(scope):
                self.assertIsNone(s['low_share'])
            if scope.rating.eq(5).all():
                self.assertTrue(all(c == 0 for c in s['concerns'].values()))

    def test_concern_distinct_low_only_overlap_and_exclusions(self):
        r = pd.DataFrame([dict(self.first, original_row_number=i+1, title='', rating=rating, text=text) for i, (rating, text) in enumerate([
            (1, 'Installation installation. Broken. Missing parts.'), (5, 'broken installation'),
            (2, 'Not loud. No noise. Noise was not an issue.'), (1, 'No recognized concern words here.')])])
        tags = tag_concerns(r)
        self.assertEqual({t['id'] for t in tags[1]}, {'installation', 'durability', 'parts'})
        self.assertEqual(tags[2], [])
        self.assertEqual(tags[3], [])
        s = summarize_scope(r, tags)
        self.assertEqual(s['low'], 3)
        self.assertEqual(s['concerns']['installation'], 1)

    def test_missing_parts_requires_physical_component_evidence(self):
        cases = [
            ('Missing instructions.', {'instructions'}),
            ('Missing manual.', {'instructions'}),
            ('Missing directions.', {'instructions'}),
            ('Missing information.', set()),
            ('Missing hose.', {'parts'}),
            ('Missing the adapter.', {'parts'}),
            ('Missing all the screws.', {'parts'}),
            ('Parts not included.', {'parts'}),
            ('The hose was missing.', {'parts'}),
            ('Arrived without a hose.', {'parts'}),
            ('Missing instructions and missing hose.', {'parts', 'instructions'}),
            ('No missing parts.', set()),
            ('The hose was not missing.', set()),
            ('No parts were missing.', set()),
            ('No missing hose. Missing screws.', {'parts'}),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                frame = pd.DataFrame([dict(self.first, original_row_number=1,
                                           title='', rating=1, text=text)])
                self.assertEqual({tag['id'] for tag in tag_concerns(frame)[1]}, expected)
        frame = pd.DataFrame([dict(self.first, original_row_number=1,
                                   title='', rating=5, text='Missing hose.')])
        self.assertEqual(tag_concerns(frame)[1], [])

    def test_quit_working_is_a_distinct_low_rated_durability_signal(self):
        for text in ('It quit working after 9 months for no reason.',
                     'It stopped working after 9 months.',
                     'It quit working. Then it quit working again.'):
            with self.subTest(text=text):
                frame = pd.DataFrame([dict(self.first, original_row_number=1,
                                           title='', rating=2, text=text)])
                tags = tag_concerns(frame)
                self.assertEqual([tag['id'] for tag in tags[1]], ['durability'])
                self.assertEqual(summarize_scope(frame, tags)['concerns']['durability'], 1)
        for rating, text in ((5, 'It quit working.'), (1, 'It never quit working.')):
            with self.subTest(rating=rating, text=text):
                frame = pd.DataFrame([dict(self.first, original_row_number=1,
                                           title='', rating=rating, text=text)])
                self.assertEqual(tag_concerns(frame)[1], [])

    def test_invalid_reviews_actionable(self):
        cases = [('rating', 0), ('rating', True), ('rating', 1.5), ('timestamp', 'bad'), ('helpful_vote', -1), ('images', ''),
                 ('verified_purchase', 'true'), ('parent_asin', ''), ('text', None)]
        for field, value in cases:
            row = dict(self.first, **{field: value})
            p = self.write('bad.jsonl', [row])
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, f'bad.jsonl: line 1, field {field}'):
                validate_records(p)
        row = dict(self.first); del row['title']
        with self.assertRaisesRegex(ValueError, 'field title'):
            validate_records(self.write('missing.jsonl', [row]))
        p = self.path / 'broken.jsonl'; p.write_text('{bad}\n')
        with self.assertRaisesRegex(ValueError, 'line 1, field <JSON>'):
            validate_records(p)

    def test_invalid_provenance_and_qa(self):
        cleaned = [json.loads(x) for x in self.cleaned.read_text().splitlines()]
        for change in ['duplicate', 'out-of-range', 'text']:
            rows = copy.deepcopy(cleaned)
            if change == 'duplicate': rows[1]['original_row_number'] = 1
            elif change == 'out-of-range': rows[0]['original_row_number'] = 1001
            else: rows[0]['text'] += ' altered'
            with self.subTest(change=change), self.assertRaises(ValueError):
                load_reviews(self.write('bad_cleaned.jsonl', rows), self.raw)
        qa = copy.deepcopy(cleaned[:1]); qa[0]['text'] = 'modified'
        with self.assertRaisesRegex(ValueError, 'QA row'):
            load_reviews(self.cleaned, self.raw, self.write('qa.jsonl', qa))

    def test_duplicate_reviews_flagged_and_retained(self):
        p = self.write('duplicates.jsonl', [self.first, self.first])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            self.assertEqual(len(validate_records(p)), 2)
        self.assertIn('exact duplicate', str(caught[0].message))

    def test_metadata_validation(self):
        m = self.metadata()
        record = m['records'][0]
        for rows, field in [([record, record], 'parent_asin'), ([dict(record, parent_asin=' ')], 'parent_asin'),
                            ([dict(record, details=[])], 'details'), ([dict(record, features=[2])], 'features')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, f'field {field}'):
                self.metadata(rows)

    def test_render_uploaded_metadata_and_reject_reviews_as_listings(self):
        parent = self.reviews.parent_asin.iloc[0]
        self.metadata([dict(parent_asin=parent, product_title='Actual fixture listing',
                            product_type='Fixture type', features=['Width: 12 inches'],
                            description='', details={})])
        path = self.path / 'metadata.jsonl'
        html, report = render_dashboard(path, metadata_label='Uploaded file: listings.jsonl',
            review_paths=(self.raw, self.cleaned, ROOT / 'output/Appliances_cleaned_50_examples.jsonl'))
        self.assertEqual(report['mode'], 'metadata-enabled')
        self.assertEqual(report['summary']['matched'], 1)
        self.assertEqual(report['summary']['reviews'], 1000)
        payload = json.loads(html.split('<script id="dashboard-data" type="application/json">', 1)[1].split('</script>', 1)[0])
        self.assertEqual(payload['metadata']['path'], 'Uploaded file: listings.jsonl')
        self.assertEqual(payload['metadata']['records'][0]['product_title'], 'Actual fixture listing')
        self.assertNotIn('user_id', payload['reviews'][0])
        # A review file must never masquerade as listing data or silently fall back.
        path.write_text(json.dumps(self.first) + '\n')
        with self.assertRaisesRegex(ValueError, 'mapped source field missing'):
            render_dashboard(path)

    def test_join_and_parent_coverage(self):
        parent = self.reviews.parent_asin.iloc[0]
        m = self.metadata([dict(parent_asin=parent, product_title='Listing', product_type=None, features='some unrelated text', description='', details={})])
        a = assess_metadata(m)
        joined = join_reviews_metadata(self.reviews, m)
        self.assertEqual(joined.original_row_number.tolist(), self.reviews.original_row_number.tolist())
        s = summarize_scope(self.reviews, self.tags, m, a)
        self.assertEqual(s['matched'], 1)
        self.assertEqual(s['metadata_share'], 1/829)
        self.assertEqual(s['coverage']['features'], 1)
        self.assertEqual(s['coverage']['description'], 0)
        m['records'][0]['parent_asin'] = 'unmatched'
        s = summarize_scope(self.reviews, self.tags, m, assess_metadata(m))
        self.assertEqual(s['metadata_share'], 0)
        self.assertIsNone(s['coverage']['features'])

    def test_empty_unavailable_unrelated_and_positive_attributes(self):
        m = self.metadata()
        a = assess_metadata(m)
        self.assertEqual(a['p']['concerns']['dimensions']['status'], 'Manual review needed')
        m['records'][0]['description'] = 'Attractive and useful product.'
        self.assertEqual(assess_metadata(m)['p']['concerns']['dimensions']['status'], 'Potential information gap')
        m['records'][0]['details'] = {'Width': '12 inches'}
        found = assess_metadata(m)['p']['concerns']['dimensions']
        self.assertEqual(found['status'], 'Available evidence')
        self.assertIn('12 inches', found['excerpts'][0]['text'])
        m = self.metadata(absent=('description',))
        self.assertEqual(assess_metadata(m)['p']['concerns']['dimensions']['status'], 'Manual review needed')

    def test_priority_thresholds_dedup_and_incomplete(self):
        m = self.metadata()
        # Priority thresholds require some listing evidence to assess.
        m['records'][0]['description'] = 'Source listing text.'
        a = assess_metadata(m)
        for count, expected in [(0, 'No gap signal under these rules'), (1, 'Low'), (2, 'Medium'), (3, 'High')]:
            r = pd.DataFrame([dict(self.first, parent_asin='p', original_row_number=i+1, title='', text='installation broken', rating=1 if i<count else 5) for i in range(4)])
            tags = tag_concerns(r)
            row = rank_listings(r, tags, m, a)[0]
            self.assertEqual(row['priority'], expected)
            self.assertEqual(row['gap_count'], count)
        a['p']['concerns']['installation']['status'] = 'Manual review needed'
        row = rank_listings(r, tags, m, a)[0]
        self.assertEqual(row['priority'], 'High')
        self.assertTrue(row['incomplete'])
        m = self.metadata(absent=('features',))
        row = rank_listings(r, tags, m, assess_metadata(m))[0]
        self.assertEqual(row['priority'], 'Not assessable')
        self.assertIsNone(row['gap_count'])

    def test_evidence_and_privacy(self):
        parent = self.reviews.parent_asin.iloc[0]
        e = get_listing_evidence(parent, self.reviews, self.tags)
        self.assertGreater(e['total'], 0)
        self.assertTrue(all('user_id' not in r for r in e['reviews']))
        self.assertIsNone(e['listing'])
        self.assertEqual(get_listing_evidence(parent, self.reviews.iloc[:0], self.tags)['total'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
