"""Review readability must not change wording, evidence scope, or row access."""
import json
import re
import unittest
from pathlib import Path

from appliance_analysis import clean_text
from review_cards import reader_paragraphs, review_excerpt, review_markup, sort_reviews


class ReviewCardTests(unittest.TestCase):
    def test_excerpts_keep_a_contiguous_source_passage(self):
        text = 'Opening context. ' * 40 + 'The instructions were confusing. ' + 'Ending context. ' * 20
        excerpt = review_excerpt(text, r'\binstructions\b')
        self.assertIn('instructions', excerpt)
        self.assertLessEqual(len(excerpt), 282)
        self.assertIn(excerpt.strip('…'), text)
        self.assertTrue(excerpt.startswith('…'))
        self.assertTrue(excerpt.endswith('…'))
        self.assertEqual(review_excerpt('Short review about instructions.', 'instructions'), 'Short review about instructions.')
        self.assertEqual(review_excerpt(''), 'No written review text.')

    def test_reader_preserves_all_source_words_and_adds_reading_breaks(self):
        source = Path(__file__).parent / 'dataset/Appliances_10000.jsonl'
        record = next(json.loads(line) for line in source.read_text().splitlines()
                      if json.loads(line)['title'] == 'Aluminum Foil to the Rescue!')
        blocks = reader_paragraphs(record['text'])
        self.assertGreater(len(blocks), 1)
        self.assertEqual(' '.join(' '.join(blocks).split()), clean_text(record['text']))
        self.assertEqual(reader_paragraphs('First paragraph.<br /><br />Second &amp; final.'),
                         ['First paragraph.', 'Second & final.'])

    def test_highlights_are_safe_and_restrained(self):
        rendered = review_markup('<script>bad</script> & fit fit fit fit', r'fit|amp')
        self.assertNotIn('<script>', rendered)
        self.assertIn('&amp;', rendered)
        self.assertEqual(rendered.count('<mark>'), 3)
        self.assertNotIn('<mark>amp</mark>;', rendered)

    def test_sorting_is_stable_and_keeps_every_row(self):
        rows = [dict(original_row_number=i, helpful_vote=helpful, rating=rating, timestamp=date)
                for i, helpful, rating, date in [
                    (1, 2, 2, '2023-01-01T00:00:00Z'),
                    (2, 5, 2, '2023-01-03T00:00:00Z'),
                    (3, 0, 1, '2023-01-02T00:00:00Z'),
                    (4, 5, 2, '2023-01-03T00:00:00Z')]]
        for order, expected in [('Most helpful', [2, 4, 1, 3]), ('Newest', [2, 4, 3, 1]),
                                ('Lowest rating', [3, 2, 4, 1])]:
            self.assertEqual([r['original_row_number'] for r in sort_reviews(rows, order)], expected)
        self.assertEqual(rows[0]['original_row_number'], 1)


if __name__ == '__main__':
    unittest.main()
