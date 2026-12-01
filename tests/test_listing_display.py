"""Presentation checks that preserve evidence and avoid rendering source markup."""
import json
import unittest
from html.parser import HTMLParser
from pathlib import Path

from app.listing_display import listing_html


class ListingDisplayTests(unittest.TestCase):
    def test_source_features_remain_separate_and_complete(self):
        source = Path(__file__).resolve().parents[1] / 'output/Appliances_metadata_10000.jsonl'
        record = next(json.loads(line) for line in source.read_text().splitlines()
                      if json.loads(line)['parent_asin'] == 'B00GPXASXK')
        rendered = listing_html(record['features'], r'\bmodel')
        self.assertEqual(rendered.count('<li>'), 5)
        class Text(HTMLParser):
            def __init__(self):
                super().__init__()
                self.text = []
            def handle_data(self, value):
                self.text.append(value)
        parser = Text()
        parser.feed(rendered)
        self.assertEqual(''.join(parser.text), ''.join(record['features']))

    def test_nested_details_keep_labels_units_and_zero(self):
        rendered = listing_html({'Width': '12 inches', 'Rank': {'Category': 0}}, 'inch')
        self.assertIn('Width', rendered)
        self.assertIn('12 <mark>inch</mark>es', rendered)
        self.assertIn('Category', rendered)
        self.assertIn('>0<', rendered)

    def test_source_html_is_escaped_and_entities_stay_intact(self):
        rendered = listing_html('<script>alert(1)</script> & model', 'script|amp|model')
        self.assertNotIn('<script>', rendered)
        self.assertIn('&amp;', rendered)
        self.assertNotIn('<mark>amp</mark>;', rendered)
        self.assertIn('<mark>model</mark>', rendered)
        self.assertEqual(listing_html(None, 'model'), '')


if __name__ == '__main__':
    unittest.main()
