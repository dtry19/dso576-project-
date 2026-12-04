"""Exercise listing evidence with Streamlit magic enabled, as in the real app."""
from tests.ui_helpers import choose_product
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.appliance_analysis import CONCERNS, load_metadata
from app.dashboard_data import DEFAULT_METADATA
from app.listing_display import listing_html


class ListingUITests(unittest.TestCase):
    def test_both_entry_points_show_listing_content_without_python_help(self):
        records = {r['parent_asin']: r for r in load_metadata(DEFAULT_METADATA)['records']}
        populated = 'B00GPXASXK'
        empty_description = next(r['parent_asin'] for r in records.values()
                                 if r['features'] and not r['description'])
        terms = next(c['terms'] for c in CONCERNS if c['id'] == 'compatibility')
        for entry_point in ('new_dashboard.py', 'streamlit_app.py'):
            with self.subTest(entry_point=entry_point):
                app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / entry_point),
                                        default_timeout=40).run()
                self.assertFalse(app.exception)
                if entry_point == 'new_dashboard.py':
                    choose_product(app)
                    app.button(key='workflow_review_product').click().run()
                for parent in (populated, empty_description):
                    with self.subTest(parent=parent):
                        app.selectbox(key='parent').set_value(parent)
                        app.selectbox(key='concern').set_value('Compatibility')
                        app.run()
                        self.assertFalse(app.exception)
                        for field in ('features', 'description', 'details'):
                            expander = next(e for e in app.expander
                                            if e.label.split(' · ')[0] == field.title())
                            expected = listing_html(records[parent][field], terms)
                            if expected:
                                self.assertEqual([m.value for m in expander.markdown], [expected])
                            else:
                                self.assertEqual([c.value for c in expander.caption],
                                                 ['Field is available but empty.'])
                            # The old inline conditional emitted a DeltaGenerator help panel,
                            # including Python source, even when the listing text was correct.
                            self.assertEqual(len(expander.get('help_info')), 0)
                            self.assertEqual(len(expander.get('code')), 0)


if __name__ == '__main__':
    unittest.main()
