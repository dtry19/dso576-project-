from tests.ui_helpers import choose_product
"""Exercise real dashboard handoffs, including filter restoration and saved work."""
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

from app.dashboard_navigation import TAB_KEY, TAB_ORDER, apply_saved_context
from app.investigation_queue import QUEUE_KEY


class SavedContextTests(unittest.TestCase):
    def test_unavailable_imported_filters_fall_back_without_losing_product_or_concern(self):
        state = {'workflow_restore': {'parent_asin': 'A', 'concern': 'noise',
                                     'filters': {'rating': 'Unknown', 'year': '1900',
                                                 'verified_purchase': 'Verified only', 'product_type': 'Gone'}}}
        options = {'rating': ['All ratings', '1 star'], 'year': ['All years', '2020'],
                   'verified': ['All purchases', 'Verified only'], 'product_type': ['All product types']}
        apply_saved_context(state, options, {'noise': 'Noise'})
        self.assertEqual(state['parent'], 'A')
        self.assertEqual(state['concern'], 'Noise')
        self.assertEqual(state['rating'], 'All ratings')
        self.assertEqual(state['year'], 'All years')
        self.assertEqual(state['verified'], 'Verified only')
        self.assertIn('Unavailable saved filters'.lower(), state['workflow_notice'].lower())


class DashboardNavigationTests(unittest.TestCase):
    def app(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'new_dashboard.py'), default_timeout=45).run()
        self.healthy(app)
        return app

    def healthy(self, app):
        self.assertFalse(app.exception, [e.message for e in app.exception])
        self.assertFalse(app.error)

    def test_comparison_reruns_keep_editable_choices_without_writing_button_state(self):
        app = self.app()
        choose_product(app)
        app.button(key='workflow_review_product').click().run()
        app.button(key='workflow_compare_product').click().run()
        self.healthy(app)
        parent = app.selectbox(key='comparison_primary').value
        app.selectbox(key='comparison_review_order').set_value('Most recent').run()
        self.healthy(app)
        self.assertEqual(app.selectbox(key='comparison_primary').value, parent)
        reader = next(b for b in app.button if b.key and b.key.startswith('comparison_read_'))
        reader.click().run()
        self.healthy(app)
        app.button(key='close_review_reader').click().run()
        self.healthy(app)
        app.button(key='workflow_comparison_back').click().run()
        self.healthy(app)
        self.assertEqual(app.session_state[TAB_KEY], 'Product Review')

    def test_overview_review_comparison_and_return_keep_scope(self):
        app = self.app()
        # Nested comparison tabs follow the five main tabs in the element tree.
        self.assertEqual(tuple(app.segmented_control(key=TAB_KEY).options), ('1  Find products', '2  Check evidence', '3  Saved checks', 'Compare products', 'Recall reference'))
        app.selectbox(key='overview_concern').set_value('Noise').run()
        filters = tuple(app.selectbox(key=k).value for k in ('rating', 'year', 'verified', 'product_type'))
        choose_product(app)
        app.button(key='workflow_review_product').click().run()
        self.healthy(app)
        self.assertEqual(app.session_state[TAB_KEY], 'Product Review')
        parent = app.selectbox(key='parent').value
        self.assertEqual(app.selectbox(key='concern').value, 'Noise')
        app.button(key='workflow_compare_product').click().run()
        self.healthy(app)
        self.assertEqual(app.session_state[TAB_KEY], 'Compare Products')
        self.assertEqual(app.selectbox(key='comparison_primary').value, parent)
        self.assertEqual(app.selectbox(key='comparison_evidence_concern').value, 'noise')
        self.assertEqual(tuple(app.selectbox(key=k).value for k in ('rating', 'year', 'verified', 'product_type')), filters)
        app.button(key='workflow_comparison_back').click().run()
        self.assertEqual(app.session_state[TAB_KEY], 'Product Review')
        self.assertEqual(app.selectbox(key='parent').value, parent)
        self.assertEqual(app.selectbox(key='concern').value, 'Noise')
        self.healthy(app)

    def test_queue_resume_restores_saved_scope_and_preserves_notes_and_status(self):
        app = self.app()
        choose_product(app)
        app.button(key='workflow_review_product').click().run()
        app.selectbox(key='rating').set_value('1–2 stars')
        app.selectbox(key='verified').set_value('Verified only')
        app.selectbox(key='concern').set_value('Durability')
        app.run()
        parent = app.selectbox(key='parent').value
        app.button(key='iq_add_current').click().run()
        app.button(key='workflow_open_queue').click().run()
        self.assertEqual(app.session_state[TAB_KEY], 'Investigation Queue')
        self.assertEqual(app.selectbox(key='iq_selected').value, parent)
        app.radio(key=f'iq_form_status_{parent}').set_value('Investigating')
        app.text_area(key=f'iq_form_notes_{parent}').input('Check source wording before acting.')
        next(b for b in app.button if b.label == 'Save changes').click().run()
        app.selectbox(key='rating').set_value('5 stars')
        app.selectbox(key='verified').set_value('All purchases')
        app.run()
        app.button(key='workflow_resume_review').click().run()
        self.healthy(app)
        self.assertEqual(app.session_state[TAB_KEY], 'Product Review')
        self.assertEqual(app.selectbox(key='parent').value, parent)
        self.assertEqual(app.selectbox(key='rating').value, '1–2 stars')
        self.assertEqual(app.selectbox(key='verified').value, 'Verified only')
        self.assertEqual(app.selectbox(key='concern').value, 'Durability')
        record = app.session_state[QUEUE_KEY][parent]
        self.assertEqual(record['status'], 'Investigating')
        self.assertEqual(record['notes'], 'Check source wording before acting.')
        next(b for b in app.button if b.label == 'Reset view').click().run()
        self.healthy(app)
        self.assertEqual(app.session_state[TAB_KEY], 'Overview')
        self.assertIn(parent, app.session_state[QUEUE_KEY])


if __name__ == '__main__':
    unittest.main()
