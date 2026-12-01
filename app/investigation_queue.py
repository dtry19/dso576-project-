"""Session-local investigation queue; manual workflow never changes analysis priority.

No database, network requests, or source-file writes. Export JSON to keep a queue
between sessions; validated imports merge by parent ASIN without duplicating work.
"""
from __future__ import annotations

import json
import html
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from app.appliance_analysis import CONCERNS, get_listing_evidence

QUEUE_KEY = 'investigation_queue_records'
STATUSES = ('To review', 'Investigating', 'Reviewed')
SCHEMA_VERSION = 1
MAX_ITEMS = 1000
MAX_UPLOAD_BYTES = 2_000_000
FILTER_FIELDS = ('rating', 'year', 'verified_purchase', 'product_type')
VIEW_KEYS = ('iq_status_filter', 'iq_search', 'iq_selected')


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def label_for(parent, metadata_lookup, record=None):
    title = metadata_lookup.get(parent, {}).get('product_title')
    if not title and record:
        title = record.get('product_title')
    title = str(title or '').replace('174;', '®').strip()
    return f'{title} · {parent}' if title else parent


def save_record(queue, parent, title, concern, filters, *, status=None, notes=None):
    """Upsert one parent; repeat saves preserve notes, status and creation time."""
    existing = queue.get(parent, {})
    timestamp = utc_now()
    if not existing and len(queue) >= MAX_ITEMS:
        raise ValueError(f'The queue supports at most {MAX_ITEMS:,} products. Export before starting another queue.')
    result = dict(queue)
    result[parent] = {
        'parent_asin': parent,
        'product_title': str(title or ''),
        'status': status if status is not None else existing.get('status', STATUSES[0]),
        'notes': notes if notes is not None else existing.get('notes', ''),
        'concern': concern,
        'filters': {key: str(filters.get(key, 'All')) for key in FILTER_FIELDS},
        'created_at': existing.get('created_at', timestamp),
        'updated_at': timestamp,
    }
    return result


def export_queue(queue):
    return json.dumps({'schema_version': SCHEMA_VERSION, 'exported_at': utc_now(),
                       'records': list(queue.values())}, indent=2, ensure_ascii=False).encode('utf-8')


def parse_queue(data, known_parents):
    """Validate the whole upload before changing any session data."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError('Queue file exceeds the 2 MB limit.')
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeDecodeError) as error:
        raise ValueError('Choose a valid investigation-queue JSON export.') from error
    if not isinstance(payload, dict) or type(payload.get('schema_version')) is not int or payload['schema_version'] != SCHEMA_VERSION:
        raise ValueError('Unsupported queue format. Use a version 1 queue export.')
    records = payload.get('records')
    if not isinstance(records, list) or len(records) > MAX_ITEMS:
        raise ValueError(f'Records must be a list of at most {MAX_ITEMS:,} products.')
    fields = {'parent_asin', 'product_title', 'status', 'notes', 'concern', 'filters', 'created_at', 'updated_at'}
    result = {}
    concern_ids = {c['id'] for c in CONCERNS}
    for index, record in enumerate(records, 1):
        prefix = f'Record {index}'
        if not isinstance(record, dict) or set(record) != fields:
            raise ValueError(f'{prefix}: missing or unexpected fields.')
        parent = record['parent_asin']
        if not isinstance(parent, str) or parent not in known_parents:
            raise ValueError(f'{prefix}: parent ASIN is not in this project dataset.')
        if parent in result:
            raise ValueError(f'{prefix}: duplicate parent ASIN {parent}.')
        for key, maximum in (('product_title', 4000), ('notes', 4000)):
            if not isinstance(record[key], str) or len(record[key]) > maximum:
                raise ValueError(f'{prefix}: {key} must be text of at most {maximum:,} characters.')
        if record['status'] not in STATUSES:
            raise ValueError(f'{prefix}: invalid review status.')
        if record['concern'] is not None and (not isinstance(record['concern'], str) or record['concern'] not in concern_ids):
            raise ValueError(f'{prefix}: unrecognized concern.')
        filters = record['filters']
        if not isinstance(filters, dict) or set(filters) != set(FILTER_FIELDS) or any(not isinstance(v, str) or len(v) > 200 for v in filters.values()):
            raise ValueError(f'{prefix}: invalid saved filter context.')
        for key in ('created_at', 'updated_at'):
            try:
                date = datetime.fromisoformat(record[key])
                if date.utcoffset() is None:
                    raise ValueError('Timezone missing')
            except (TypeError, ValueError):
                raise ValueError(f'{prefix}: {key} must be an ISO timestamp with timezone.') from None
        result[parent] = dict(record)
    return result


def merge_queue(existing, incoming):
    """Existing local work wins on duplicates; imports never overwrite notes."""
    if len(set(existing) | set(incoming)) > MAX_ITEMS:
        raise ValueError(f'Merged queue exceeds {MAX_ITEMS:,} products. Remove some items first.')
    return {**incoming, **existing}


def queue_table(queue, scope, ranking, metadata_lookup):
    """Recompute counts from current scope, never reuse saved snapshot metrics."""
    totals = scope.groupby('parent_asin').rating.agg(total='size', low=lambda v: int(v.le(2).sum()))
    priorities = {r['parent_asin']: r['priority'] for r in ranking}
    rows = []
    for parent, record in queue.items():
        current = parent in totals.index
        rows.append({
            'Product / parent ASIN': label_for(parent, metadata_lookup, record),
            'My review status': record['status'],
            'Reviews in current view': int(totals.loc[parent, 'total']) if current else 0,
            'Low-rated in current view': int(totals.loc[parent, 'low']) if current else 0,
            'Calculated priority': priorities.get(parent, 'No reviews in current view'),
            'Next action / notes': record['notes'],
            'Parent ASIN': parent,
        })
    return pd.DataFrame(rows)


def csv_bytes(frame):
    # Prevent customer text or notes being interpreted as spreadsheet formulas.
    def cell(value):
        return "'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')) else value
    return frame.map(cell).to_csv(index=False).encode('utf-8-sig')


def reset_queue_view():
    """Reset display controls only; the manager's saved work stays intact."""
    for key in list(st.session_state):
        if key in VIEW_KEYS or key.startswith(('iq_form_', 'iq_remove_confirm_')):
            st.session_state.pop(key, None)


def render_save_button(parent, metadata_lookup, concern, filters, *, on_open_queue=None):
    queue = st.session_state.setdefault(QUEUE_KEY, {})
    saved = parent in queue
    changed = saved and (queue[parent]['concern'] != concern or queue[parent]['filters'] != filters)
    label = 'Update saved context' if changed else 'Saved in queue' if saved else 'Save for investigation'
    if st.button(label, key='iq_add_current', disabled=saved and not changed, type='primary'):
        title = metadata_lookup.get(parent, {}).get('product_title')
        try:
            st.session_state[QUEUE_KEY] = save_record(queue, parent, title, concern, filters)
        except ValueError as error:
            st.error(str(error))
        else:
            st.session_state['iq_notice'] = 'Product added to your queue.'
            st.rerun()
    st.caption('Open Investigation Queue to track your next action.' if saved else 'Keep this product for follow-up without changing its priority.')
    if saved and on_open_queue:
        st.button('Open Investigation Queue →', key='workflow_open_queue',
                  on_click=on_open_queue, args=(parent,))


def render_investigation_queue(scope, tags, ranking, metadata_lookup, all_parents, *, on_resume=None, on_review=None):
    queue = st.session_state.setdefault(QUEUE_KEY, {})
    saved_parent = st.session_state.pop('iq_after_save_parent', None)
    if saved_parent in queue:
        st.session_state['iq_status_filter'] = 'All statuses'
        st.session_state['iq_selected'] = saved_parent
    heading, download = st.columns([3, 1])
    with heading:
        st.subheader('Your investigation queue')
        st.write('Choose a saved product, note what to check, and update your progress.')
    with download:
        if queue:
            st.download_button('Download backup', export_queue(queue), 'investigation-queue.json',
                               'application/json', key='iq_export_json', width='stretch',
                               help='Save all products and notes as a JSON file. Restore it below in a future session.')
    st.caption('Saved for this session only. Download a backup before closing. Filters and Reset do not delete your queue.')
    notice = st.session_state.pop('iq_notice', None)
    if notice:
        st.success(notice)

    if not queue:
        st.info('Your queue is empty. Open Product Review, choose a product, and click “Save for investigation.”')
        if on_review:
            st.button('Go to Product Review →', key='workflow_queue_start', on_click=on_review)
    else:
        counts = {status: sum(r['status'] == status for r in queue.values()) for status in STATUSES}
        st.caption(f"{len(queue)} saved · {counts['To review']} to review · {counts['Investigating']} investigating · {counts['Reviewed']} reviewed")
        table = queue_table(queue, scope, ranking, metadata_lookup)
        filters_col, picker_col = st.columns([1, 3])
        with filters_col:
            status_filter = st.selectbox('Filter by status', ('All statuses', *STATUSES), key='iq_status_filter')
        visible = table if status_filter == 'All statuses' else table[table['My review status'].eq(status_filter)]
        if visible.empty:
            with picker_col:
                st.info('No saved products have this status. Choose another status to see your queue.')
        else:
            options = visible['Parent ASIN'].tolist()
            if st.session_state.get('iq_selected') not in options:
                st.session_state['iq_selected'] = options[0]
            with picker_col:
                parent = st.selectbox('Saved product', options,
                                      format_func=lambda p: label_for(p, metadata_lookup, queue[p]),
                                      key='iq_selected', help='Type a product name or parent ASIN to search.')
            record = queue[parent]
            title = metadata_lookup.get(parent, {}).get('product_title') or record['product_title'] or parent
            st.markdown(f'<div style="font-size:17px;font-weight:650;line-height:1.5;margin:10px 0 4px">{html.escape(str(title).replace("174;", "®"))}</div>', unsafe_allow_html=True)
            current = table[table['Parent ASIN'].eq(parent)].iloc[0]
            count = int(current['Reviews in current view'])
            low = int(current['Low-rated in current view'])
            st.caption(f"Parent ASIN {parent} · {count} reviews · {low} low-rated (1–2 stars) under the sidebar filters")
            if not count:
                st.info('This product has no reviews under the current sidebar filters. It is still saved; broaden the filters to see evidence.')
            if on_resume:
                st.button('Resume product review →', key='workflow_resume_review',
                          on_click=on_resume, args=(record,))
                st.caption('Restores this product’s saved concern and sidebar filters. Unsaved form edits are not carried over.')

            with st.form(f'iq_form_{parent}_{record["updated_at"]}'):
                status = st.radio('Review status', STATUSES, index=STATUSES.index(record['status']),
                                  horizontal=True, key=f'iq_form_status_{parent}')
                notes = st.text_area('What needs checking?', value=record['notes'], max_chars=4000,
                                     height=100, placeholder='Example: Confirm whether the warranty covers the issue mentioned in reviews.',
                                     key=f'iq_form_notes_{parent}')
                if st.form_submit_button('Save changes', type='primary'):
                    st.session_state[QUEUE_KEY] = save_record(queue, parent, record['product_title'], record['concern'], record['filters'], status=status, notes=notes.strip())
                    st.session_state['iq_notice'] = 'Changes saved.'
                    st.session_state['iq_after_save_parent'] = parent
                    st.rerun()
            st.caption('Review status is your progress. It does not change the calculated investigation priority.')

            with st.expander('See review evidence and saved details'):
                st.write(f"Calculated priority: {current['Calculated priority']}")
                concern_label = next((c['label'] for c in CONCERNS if c['id'] == record['concern']), 'All concerns')
                st.write(f'Saved concern: {concern_label}')
                evidence = (get_listing_evidence(parent, scope, tags, concern=record['concern'])
                            if count else {'total': 0})
                if evidence['total']:
                    support = [r for r in evidence['reviews'] if r['rating'] <= 2]
                    if not support:
                        st.info('No supporting low-rated reviews for this saved concern under the current filters.')
                    for review in support[:3]:
                        with st.container(border=True):
                            st.write(f'{int(review["rating"])}★ · {review["title"] or "Untitled review"}')
                            text = review['text']
                            st.text(text[:650] + ('…' if len(text) > 650 else ''))
                            st.caption(f'{review["timestamp"].split("T")[0]} · Item {review["asin"]} · Source row {review["original_row_number"]}')
                    if len(support) > 3:
                        st.caption(f'Showing 3 of {len(support)} supporting reviews. Product Review has the full review reader.')
                else:
                    st.caption('No review evidence is available under the current sidebar filters.')
                st.caption('Saved filters: ' + ' · '.join(f'{k.replace("_", " ")}: {v}' for k, v in record['filters'].items()))
                updated = datetime.fromisoformat(record['updated_at']).astimezone(timezone.utc)
                st.caption(f'Last saved {updated:%b %d, %Y at %H:%M UTC}. Evidence above follows the current filters, not this saved context.')

        with st.expander(f'View saved products ({len(queue)})'):
            st.dataframe(table.drop(columns=['Parent ASIN']), hide_index=True, width='stretch')
            st.caption('This list includes every saved item. Counts and calculated priorities follow the sidebar filters.')
            st.download_button('Download spreadsheet (CSV)', csv_bytes(table), 'investigation-queue.csv',
                               'text/csv', key='iq_export_csv')

        if not visible.empty:
            with st.expander('Remove selected product'):
                confirmed = st.checkbox('Also remove its notes from this session', key=f'iq_remove_confirm_{parent}')
                if st.button('Remove from queue', disabled=not confirmed, key=f'iq_remove_{parent}'):
                    st.session_state[QUEUE_KEY] = {p: r for p, r in queue.items() if p != parent}
                    reset_queue_view()
                    st.session_state['iq_notice'] = 'Product removed from the queue.'
                    st.rerun()

    with st.expander('Restore a downloaded queue'):
        st.caption('Choose a JSON backup to restore your products and notes. Existing notes in this session are kept when a product appears in both files. This does not change review data or calculated priorities.')
        uploaded = st.file_uploader('Queue backup (.json)', type=['json'], key='iq_import_file')
        if st.button('Restore queue', key='iq_import', disabled=uploaded is None):
            try:
                incoming = parse_queue(uploaded.getvalue(), all_parents)
                merged = merge_queue(queue, incoming)
            except ValueError as error:
                st.error(f'Queue not restored: {error}')
            else:
                added = len(merged) - len(queue)
                skipped = len(set(queue) & set(incoming))
                st.session_state[QUEUE_KEY] = merged
                reset_queue_view()
                st.session_state['iq_notice'] = f'Restored {added} products. Kept notes for {skipped} products already in your queue.'
                st.rerun()
