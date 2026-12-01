"""Review readability must not change wording, evidence scope, or row access."""
import json
import re
import unittest
from pathlib import Path

from app.appliance_analysis import clean_text
from app.review_cards import reader_paragraphs, review_content, review_excerpt, review_markup, sort_reviews


class ReviewCardTests(unittest.TestCase):
    def test_media_markers_are_separate_from_readable_evidence(self):
        source = '[[VIDEOID:abc123]] The lid is thin. [[IMAGEID:image123]] Ice melts.'
        text, references = review_content(source)
        self.assertEqual(text, 'The lid is thin. Ice melts.')
        self.assertEqual(references, [
            {'kind': 'VIDEOID', 'id': 'abc123', 'label': ''},
            {'kind': 'IMAGEID', 'id': 'image123', 'label': ''}])
        self.assertEqual(review_excerpt(source), text)
        self.assertEqual(reader_paragraphs(source), [text])
        self.assertEqual(review_excerpt('[[VIDEOID:abc123]]'), 'No written review text.')

    def test_product_reference_keeps_reviewers_product_name(self):
        text, references = review_content('I bought [[ASIN:B003X46LHG Bubba Brands Mug]] instead.')
        self.assertEqual(text, 'I bought Bubba Brands Mug instead.')
        self.assertEqual(references[0]['id'], 'B003X46LHG')
        self.assertEqual(review_content('Keep [brackets] and [[ordinary text]] intact.')[0],
                         'Keep [brackets] and [[ordinary text]] intact.')

    def test_bundled_reference_markers_do_not_leak_into_readable_text(self):
        source = Path(__file__).resolve().parents[1] / 'dataset/Appliances_10000.jsonl'
        count = 0
        for line in source.read_text().splitlines():
            raw = json.loads(line)['text']
            text, references = review_content(raw)
            if references:
                count += 1
                self.assertNotRegex(review_excerpt(raw), r'\[\[(?:VIDEOID|IMAGEID|ASIN):')
                self.assertNotRegex(' '.join(reader_paragraphs(raw)), r'\[\[(?:VIDEOID|IMAGEID|ASIN):')
                self.assertTrue(all(r['id'] in raw for r in references))
        self.assertGreater(count, 0)

    def test_video_notice_and_original_evidence_are_available_in_reader(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string('''
import json
from app.dashboard_data import CLEAN_REVIEWS, RAW_REVIEWS
from app.review_cards_ui import render_review_cards
row = next(json.loads(line) for line in CLEAN_REVIEWS.read_text().splitlines()
           if '5a3f6b4ad2e4e41e8ae786900d579a60' in line)
render_review_cards([row], {}, None, ['test'], RAW_REVIEWS)
''', default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertNotIn('[[VIDEOID:', ' '.join(m.value for m in app.markdown))
        self.assertEqual(len([b for b in app.button if b.label == 'Video evidence · View details']), 1)
        next(b for b in app.button if b.label == 'Read full review').click().run()
        self.assertFalse(app.exception)
        self.assertNotIn('[[VIDEOID:', ' '.join(m.value for m in app.markdown))
        details = next(e for e in app.expander if e.label == 'Source evidence details')
        self.assertIn('not included in this dataset', details.caption[0].value)
        self.assertIn('5a3f6b4ad2e4e41e8ae786900d579a60', details.text[0].value)
        original = next(e for e in app.expander if e.label == 'Original source text')
        self.assertTrue(original.text[0].value.startswith('[[VIDEOID:'))

    def test_direct_video_evidence_action_only_appears_on_video_reviews(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string('''
import json
from app.dashboard_data import CLEAN_REVIEWS, RAW_REVIEWS
from app.review_cards_ui import render_review_cards
records = [json.loads(line) for line in CLEAN_REVIEWS.read_text().splitlines()]
video = next(row for row in records if '5a3f6b4ad2e4e41e8ae786900d579a60' in row['text'])
plain = next(row for row in records if '[[' not in row['text'])
render_review_cards([video, plain], {}, None, ['test'], RAW_REVIEWS)
''', default_timeout=20).run()
        self.assertFalse(app.exception)
        buttons = [b for b in app.button if b.label == 'Video evidence · View details']
        self.assertEqual(len(buttons), 1)
        buttons[0].click().run()
        self.assertFalse(app.exception)
        self.assertIn('does not include the video file or a playable link', app.info[0].value)
        self.assertTrue(any('privacy restrictions have not been confirmed' in c.value for c in app.caption))
        details = next(e for e in app.expander if e.label == 'Video source references')
        self.assertIn('5a3f6b4ad2e4e41e8ae786900d579a60', details.text[0].value)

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
        source = Path(__file__).resolve().parents[1] / 'dataset/Appliances_10000.jsonl'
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
