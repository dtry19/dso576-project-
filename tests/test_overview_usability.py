"""A concern narrows products; search has a useful, recoverable empty state."""
from tests.ui_helpers import choose_product
from pathlib import Path
import unittest
import json
import pandas as pd
from streamlit.testing.v1 import AppTest

class OverviewUsabilityTests(unittest.TestCase):
    def test_topic_counts_and_search_recovery(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'new_dashboard.py'), default_timeout=60).run()
        self.assertTrue(app.button(key='workflow_review_product').disabled)
        app.selectbox(key='overview_concern').set_value('Noise').run()
        self.assertFalse(app.exception)
        table = pd.DataFrame(json.loads(app.get('bidi_component')[0].proto.json)['rows'])
        self.assertGreater(len(table), 0)
        self.assertTrue(table['Concern reviews'].gt(0).all())
        self.assertTrue(table['Concern reviews'].le(table['Low-rated']).all())
        self.assertTrue(table['Concern reviews'].le(table['Reviews']).all())
        app.text_input(key='product_search').input('zzzz-no-such-product-unique').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('No products match' in item.value for item in app.info))
        self.assertFalse(any(b.key == 'workflow_review_product' for b in app.button))
        app.text_input(key='product_search').input('').run()
        self.assertTrue(app.button(key='workflow_review_product').disabled)
        choose_product(app)
        self.assertFalse(app.button(key='workflow_review_product').disabled)
        choose_product(app, None)
        self.assertTrue(app.button(key='workflow_review_product').disabled)
        choose_product(app)
        app.button(key='workflow_review_product').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key='concern').value, 'Noise')

if __name__ == '__main__':
    unittest.main()
