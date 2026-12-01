"""Checks for the expanded sample while retaining the original audit fixtures."""
import hashlib
import json
import unittest

from app.appliance_analysis import load_reviews, load_metadata, join_reviews_metadata
from app.dashboard_data import ROOT, RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS, DEFAULT_METADATA


class ExpandedDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = [json.loads(s) for s in RAW_REVIEWS.read_text().splitlines()]
        cls.frame = load_reviews(CLEAN_REVIEWS, RAW_REVIEWS, QA_REVIEWS)

    def test_genuine_extension_preserves_original(self):
        base = ROOT / 'dataset/Appliances_sample.jsonl'
        original = [json.loads(s) for s in base.read_text().splitlines()]
        self.assertEqual(len(self.raw), 10_000)
        self.assertEqual(self.raw[:len(original)], original)
        signatures = [json.dumps(row, sort_keys=True) for row in self.raw]
        self.assertEqual(len(set(signatures)), len(signatures))
        provenance = json.loads(RAW_REVIEWS.with_suffix('.provenance.json').read_text())
        self.assertEqual(provenance['added_count'], 9_000)
        self.assertEqual(len(provenance['source_rows']), len(self.raw))
        for key, path in (('base_sha256', base), ('raw_sha256', RAW_REVIEWS), ('cleaned_sha256', CLEAN_REVIEWS)):
            self.assertEqual(provenance[key], hashlib.sha256(path.read_bytes()).hexdigest())

    def test_cleaned_reviews_reconcile_and_qa_is_subset(self):
        self.assertEqual(len(self.frame), 10_000)
        self.assertEqual(int(self.frame.rating.le(2).sum()), sum(r['rating'] <= 2 for r in self.raw))
        self.assertEqual(int(self.frame.verified_purchase.sum()), sum(r['verified_purchase'] for r in self.raw))
        self.assertEqual(self.frame.parent_asin.nunique(), len({r['parent_asin'] for r in self.raw}))
        self.assertEqual(len(QA_REVIEWS.read_text().splitlines()), 50)

    def test_matching_listings_preserve_review_rows(self):
        metadata = load_metadata(DEFAULT_METADATA)
        joined = join_reviews_metadata(self.frame, metadata)
        parents = set(self.frame.parent_asin)
        listing_parents = {r['parent_asin'] for r in metadata['records']}
        self.assertEqual(listing_parents, parents)
        self.assertEqual(len(joined), 10_000)
        self.assertTrue(joined.metadata_matched.all())
        self.assertEqual(joined.original_row_number.tolist(), self.frame.original_row_number.tolist())


if __name__ == '__main__':
    unittest.main()
