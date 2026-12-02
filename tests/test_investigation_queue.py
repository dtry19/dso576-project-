"""Pure-data and Streamlit regressions for the investigation queue."""
import copy
import json
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

from app.investigation_queue import (
    QUEUE_KEY, export_queue, merge_queue, parse_queue, queue_table, save_record, csv_bytes,
)

FILTERS = dict(rating='All ratings', year='All years', verified_purchase='All purchases', product_type='All product types')


def sample_queue():
    return save_record({}, 'A', 'Source title', 'durability', FILTERS)


class QueueDataTests(unittest.TestCase):
    def test_save_is_deduplicated_and_preserves_progress(self):
        initial = save_record({}, 'A', 'Source title', 'durability', FILTERS, status='Investigating', notes='Check care guidance')
        updated = save_record(initial, 'A', 'Source title', 'durability', FILTERS)
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated['A']['notes'], 'Check care guidance')
        self.assertEqual(updated['A']['status'], 'Investigating')
        self.assertEqual(initial['A']['created_at'], updated['A']['created_at'])
        self.assertIsNot(initial, updated)

    def test_round_trip_and_merge_existing_notes_win(self):
        queue = sample_queue()
        restored = parse_queue(export_queue(queue), {'A', 'B'})
        self.assertEqual(restored, queue)
        incoming = copy.deepcopy(restored)
        incoming['A']['notes'] = 'Different note in imported file'
        incoming.update(save_record({}, 'B', 'Second source title', None, FILTERS))
        merged = merge_queue(queue, incoming)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged['A']['notes'], queue['A']['notes'])

    def test_invalid_imports_do_not_change_existing_queue(self):
        original = sample_queue(); before = copy.deepcopy(original)
        good = json.loads(export_queue(original))
        bad_cases = [b'not json', b'[]', b'{}', b'x' * 2_000_001]
        for field, value in [('parent_asin', 'OTHER'), ('status', 'Defective'), ('notes', ['invalid']), ('created_at', '2026-01-01'), ('filters', {'rating': 5}), ('concern', 'invented')]:
            broken = copy.deepcopy(good); broken['records'][0][field] = value
            bad_cases.append(json.dumps(broken).encode())
        duplicate = copy.deepcopy(good); duplicate['records'] *= 2
        bad_cases.append(json.dumps(duplicate).encode())
        for data in bad_cases:
            with self.subTest(data=data[:90]):
                with self.assertRaises(ValueError): parse_queue(data, {'A'})
        self.assertEqual(original, before)

    def test_filter_changes_never_remove_items_or_leave_stale_metrics(self):
        queue = sample_queue()
        reviews = pd.DataFrame({'parent_asin': ['A', 'A', 'B'], 'rating': [1, 5, 2]})
        ranking = [dict(parent_asin='A', priority='Low')]
        table = queue_table(queue, reviews, ranking, {})
        self.assertEqual(table.iloc[0]['Reviews in current view'], 2)
        self.assertEqual(table.iloc[0]['Low-rated in current view'], 1)
        table = queue_table(queue, reviews[reviews.rating.eq(5)], ranking, {})
        self.assertEqual(table.iloc[0]['Low-rated in current view'], 0)
        empty = queue_table(queue, reviews.iloc[:0], [], {})
        self.assertEqual(empty.iloc[0]['Reviews in current view'], 0)
        self.assertEqual(empty.iloc[0]['Calculated priority'], 'No reviews in current view')
        self.assertIn('A', queue)

    def test_csv_preserves_numeric_counts_and_neutralizes_formulas(self):
        frame = pd.DataFrame({'Notes': ['=HYPERLINK("url")', '+SUM(1,2)', 'Ordinary note'], 'Reviews': [3, 2, 1]})
        result = csv_bytes(frame).decode('utf-8-sig')
        self.assertIn("'=HYPERLINK", result)
        self.assertIn("'+SUM", result)
        self.assertIn('Ordinary note,1', result)


HARNESS = '''
import pandas as pd
import streamlit as st
from app.investigation_queue import render_save_button, render_investigation_queue, reset_queue_view
rows = pd.DataFrame([
 {'parent_asin':'A','asin':'A1','rating':1,'original_row_number':1,'title':'Stopped working','text':'It broke after a month.','timestamp':'2023-01-01T00:00:00','helpful_vote':2,'verified_purchase':True},
 {'parent_asin':'A','asin':'A1','rating':5,'original_row_number':2,'title':'Works well','text':'Works well.','timestamp':'2023-01-02T00:00:00','helpful_vote':0,'verified_purchase':True},
 {'parent_asin':'B','asin':'B1','rating':2,'original_row_number':3,'title':'Too loud','text':'It is loud.','timestamp':'2023-01-03T00:00:00','helpful_vote':1,'verified_purchase':False},
])
view=st.selectbox('Test global scope',['All','Five stars','Empty'],key='test_scope')
if st.button('Reset filters',key='test_reset'):
 st.session_state['test_reset_requested']=True
 reset_queue_view()
 st.rerun()
'''
# Reset must run before the associated test widget is created.
HARNESS = HARNESS.replace("view=st.selectbox", "if st.session_state.pop('test_reset_requested',False): st.session_state['test_scope']='All'\nview=st.selectbox")
HARNESS += '''
scope=rows if view=='All' else rows[rows.rating.eq(5)] if view=='Five stars' else rows.iloc[:0]
lookup={'A':{'product_title':'Real source title'},'B':{'product_title':'Second source title'}}
tags={1:[{'id':'durability'}],2:[],3:[{'id':'noise'}]}
filters={'rating':view,'year':'All years','verified_purchase':'All purchases','product_type':'All product types'}
render_save_button('A',lookup,'durability',filters)
ranking=[{'parent_asin':p,'priority':'Not assessable'} for p in scope.parent_asin.unique()]
render_investigation_queue(scope,tags,ranking,lookup,{'A','B'})
'''


class QueueAppTests(unittest.TestCase):
    def app(self):
        app = AppTest.from_string(HARNESS, default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def test_empty_queue_add_duplicate_update_status_and_notes(self):
        app = self.app()
        self.assertTrue(any('No saved checks yet' in x.value for x in app.info))
        app.button(key='iq_add_current').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state[QUEUE_KEY]), 1)
        self.assertTrue(app.button(key='iq_add_current').disabled)
        app.radio(key='iq_form_status_A').set_value('Investigating')
        app.text_area(key='iq_form_notes_A').input('Check warranty coverage')
        next(b for b in app.button if b.label=='Save changes').click().run()
        self.assertFalse(app.exception)
        record = app.session_state[QUEUE_KEY]['A']
        self.assertEqual(record['status'], 'Investigating')
        self.assertEqual(record['notes'], 'Check warranty coverage')
        self.assertEqual(record['filters']['rating'], 'All')

    def test_status_change_keeps_selected_product_visible(self):
        app = self.app()
        app.button(key='iq_add_current').click().run()
        app.selectbox(key='iq_status_filter').select('To review').run()
        app.radio(key='iq_form_status_A').set_value('Reviewed')
        next(b for b in app.button if b.label=='Save changes').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key='iq_status_filter').value, 'All statuses')
        self.assertEqual(app.selectbox(key='iq_selected').value, 'A')
        self.assertEqual(app.session_state[QUEUE_KEY]['A']['status'], 'Reviewed')

    def test_filter_scope_reset_and_status_filter_preserve_saved_work(self):
        app = self.app()
        app.button(key='iq_add_current').click().run()
        app.selectbox(key='test_scope').select('Empty').run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state[QUEUE_KEY]), 1)
        self.assertEqual(app.dataframe[0].value.iloc[0]['Reviews in current view'], 0)
        self.assertTrue(any('no reviews under' in x.value for x in app.info))
        app.selectbox(key='iq_status_filter').select('Reviewed').run()
        self.assertTrue(any('No saved products have this status' in x.value for x in app.info))
        app.button(key='test_reset').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state[QUEUE_KEY]), 1)
        self.assertEqual(app.selectbox(key='iq_status_filter').value, 'All statuses')
        self.assertEqual(app.dataframe[0].value.iloc[0]['Reviews in current view'], 2)

    def test_removal_requires_checkbox_and_does_not_touch_source(self):
        app = self.app()
        app.button(key='iq_add_current').click().run()
        self.assertTrue(app.button(key='iq_remove_A').disabled)
        app.checkbox(key='iq_remove_confirm_A').check().run()
        app.button(key='iq_remove_A').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state[QUEUE_KEY], {})


if __name__ == '__main__': unittest.main()
