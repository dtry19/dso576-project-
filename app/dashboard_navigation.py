"""Callbacks for handoffs between existing dashboard views."""
from __future__ import annotations

import streamlit as st

TAB_KEY = 'dashboard_view'
TAB_ORDER = ('Overview', 'Product Review', 'Investigation Queue', 'Compare Products', 'Safety Context')
FILTER_KEYS = {'rating': 'rating', 'year': 'year', 'verified_purchase': 'verified',
               'product_type': 'product_type'}


def go_to_tab(label):
    st.session_state[TAB_KEY] = label


def review_product(parent, concern_label):
    st.session_state['parent'] = parent
    st.session_state['concern'] = concern_label
    go_to_tab('Product Review')


def compare_product(parent, concern, review_count):
    st.session_state['comparison_primary'] = parent
    # Honor the chosen product even if a previous minimum would exclude it.
    minimum = st.session_state.get('comparison_minimum', 1)
    if minimum > review_count:
        st.session_state['comparison_minimum'] = 1
        st.session_state['workflow_notice'] = 'Minimum comparison reviews reset to 1 to include your selected product.'
    st.session_state['comparison_evidence_concern'] = concern or 'all'
    go_to_tab('Compare Products')


def open_queue(parent=None):
    if parent:
        st.session_state['iq_selected'] = parent
        st.session_state['iq_status_filter'] = 'All statuses'
    go_to_tab('Investigation Queue')


def resume_investigation(record):
    # Apply before sidebar widgets are instantiated on the next run.
    st.session_state['workflow_restore'] = record
    go_to_tab('Product Review')


def apply_saved_context(state, options, concern_labels):
    record = state.pop('workflow_restore', None)
    if not record:
        return
    adjusted = []
    for field, key in FILTER_KEYS.items():
        saved = record['filters'].get(field)
        valid = options[key]
        state[key] = saved if saved in valid else valid[0]
        if saved not in valid:
            adjusted.append(field.replace('_', ' '))
    state['parent'] = record['parent_asin']
    state['concern'] = concern_labels.get(record['concern'], 'All concerns')
    state['workflow_notice'] = ('Restored the saved product, concern, and filters.' if not adjusted else
                               'Restored the saved investigation. Unavailable saved filters reset: ' + ', '.join(adjusted) + '.')
