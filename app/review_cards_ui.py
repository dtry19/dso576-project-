"""Review cards, five-row pages, and an on-demand full-review reader."""
from __future__ import annotations

import hashlib
import html
import json
from pathlib import Path

import streamlit as st

from app.appliance_analysis import CONCERNS
from app.review_cards import PAGE_SIZE, SORT_OPTIONS, reader_paragraphs, review_content, review_excerpt, review_markup, sort_reviews


@st.cache_data(show_spinner=False)
def original_review_texts(path: str, modified: int):
    # modified participates in the cache key when prepared inputs change.
    return {i: json.loads(line)['text'] for i, line in enumerate(Path(path).read_text().splitlines(), 1) if line.strip()}


def select_review_concern(concern_id):
    st.session_state['concern'] = next(c['label'] for c in CONCERNS if c['id'] == concern_id)


def move_review_page(delta):
    st.session_state['review_cards_page'] = max(0, st.session_state.get('review_cards_page', 0) + delta)


def reference_note(references):
    kinds = {reference['kind'] for reference in references}
    return ' · '.join(label for kind, label in (
        ('VIDEOID', 'Video referenced'), ('IMAGEID', 'Image referenced'),
        ('ASIN', 'Product referenced')) if kind in kinds)


@st.dialog('Video evidence', width='large')
def open_video_evidence(row, videos):
    st.markdown(f'#### {html.escape(row["title"] or "Untitled review")}')
    st.caption(f'Review {int(row["original_row_number"])} · {row["timestamp"].split("T", 1)[0]} · Item ASIN {row["asin"]}')
    st.info('The source review references a video. Playback is unavailable because this dataset '
            'does not include the video file or a playable link.')
    st.caption('The source does not specify why the video is unavailable; privacy restrictions have not been confirmed.')
    with st.expander('Video source references'):
        for video in videos:
            st.text(f'Video reference: {video["id"]}')
    if st.button('Close video evidence', key='close_video_evidence', width='stretch'):
        st.rerun()


@st.dialog('Full customer review', width='large')
def open_review_reader(row, raw_text, pattern):
    st.markdown(f'#### {html.escape(row["title"] or "Untitled review")}')
    date = row['timestamp'].split('T', 1)[0]
    verified = 'Verified purchase' if row['verified_purchase'] else 'Not verified'
    st.caption(f'{int(row["rating"])} out of 5 stars · {date} · {verified} · {int(row["helpful_vote"]):,} helpful votes')
    _, references = review_content(raw_text)
    if references:
        st.caption(reference_note(references))
        with st.expander('Source evidence details'):
            if any(r['kind'] in ('VIDEOID', 'IMAGEID') for r in references):
                st.caption('The source review references media. The media files are not included in this dataset.')
            for reference in references:
                label = {'VIDEOID': 'Video', 'IMAGEID': 'Image', 'ASIN': 'Product'}[reference['kind']]
                st.text(f'{label} reference: {reference["id"]}' +
                        (f' · {reference["label"]}' if reference['label'] else ''))
        with st.expander('Original source text'):
            st.text(raw_text)
    with st.container(height=420, border=True):
        paragraphs = ''.join(f'<p>{review_markup(p, pattern)}</p>' for p in reader_paragraphs(raw_text))
        st.markdown(f'<div class="review-reader-text">{paragraphs or "No written review text."}</div>', unsafe_allow_html=True)
    st.caption('Review wording preserved; source reference markers are shown separately and paragraph breaks are adjusted for readability.')
    st.caption(f'Review {int(row["original_row_number"])} · Item ASIN {row["asin"]} · Parent ASIN {row["parent_asin"]}')
    if st.button('Close review', key='close_review_reader', width='stretch'):
        st.rerun()


def render_review_cards(rows, tags, selected_rule, scope, raw_path):
    st.markdown('''<style>
      [class*="st-key-review_card_"] {background:white; border-radius:12px;}
      .review-card-heading {display:flex; align-items:baseline; gap:10px; margin-bottom:4px;}
      .review-card-rating {color:#9b5700; background:#fff3dd; padding:2px 7px;
        border-radius:6px; font-weight:800; white-space:nowrap; font-size:14px;}
      .review-card-title {font-size:16px; font-weight:700; line-height:1.45; color:#172235;
        display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden;}
      .review-card-excerpt {color:#415065; line-height:1.65; margin:10px 0;
        overflow-wrap:anywhere; font-size:14px;}
      .review-reader-text {max-width:68ch; margin:0 auto; font-size:16px; color:#26364a;
        line-height:1.8; overflow-wrap:anywhere;}
      .review-reader-text p {white-space:pre-wrap; margin:0 0 1.1em;}
      mark {background:#fff0b3; color:inherit; padding:0 2px; border-radius:2px;}
    </style>''', unsafe_allow_html=True)
    if not rows:
        st.info('No supporting low-rated reviews for this product and concern under the active filters.')
        return
    order = st.selectbox('Sort reviews', SORT_OPTIONS, key='review_sort')
    ordered = sort_reviews(rows, order)
    signature = hashlib.sha256(json.dumps([scope, order, [int(r['original_row_number']) for r in ordered]],
                                         sort_keys=True).encode()).hexdigest()
    if st.session_state.get('review_cards_scope') != signature:
        st.session_state['review_cards_scope'] = signature
        st.session_state['review_cards_page'] = 0
    pages = (len(ordered) + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(st.session_state.get('review_cards_page', 0), pages - 1)
    st.session_state['review_cards_page'] = page
    start = page * PAGE_SIZE
    st.caption(f'Showing {start+1}–{min(start+PAGE_SIZE, len(ordered))} of {len(ordered):,} low-rated reviews')
    pattern = selected_rule['pattern'] if selected_rule else None
    originals = original_review_texts(str(raw_path), raw_path.stat().st_mtime_ns)
    for row in ordered[start:start+PAGE_SIZE]:
        review_id = int(row['original_row_number'])
        with st.container(border=True, key=f'review_card_{review_id}'):
            st.markdown(f'<div class="review-card-heading"><span class="review-card-rating">{int(row["rating"])}★</span>'
                        f'<span class="review-card-title">{html.escape(row["title"] or "Untitled review")}</span></div>',
                        unsafe_allow_html=True)
            verified = 'Verified purchase' if row['verified_purchase'] else 'Not verified'
            _, references = review_content(originals.get(review_id, row['text']))
            videos = [reference for reference in references if reference['kind'] == 'VIDEOID']
            with st.container(horizontal=True, vertical_alignment='center'):
                st.caption(f'{row["timestamp"].split("T", 1)[0]} · {verified} · {int(row["helpful_vote"]):,} helpful votes')
                if videos:
                    if st.button('Video evidence · View details', icon=':material/videocam:',
                                 key=f'video_evidence_{review_id}', type='tertiary',
                                 help='View video availability and source references for this review.'):
                        open_video_evidence(row, videos)
            excerpt = review_excerpt(row['text'], pattern)
            st.markdown(f'<p class="review-card-excerpt">{review_markup(excerpt, pattern)}</p>', unsafe_allow_html=True)
            other_references = [reference for reference in references if reference['kind'] != 'VIDEOID']
            if other_references:
                st.caption(reference_note(other_references) + ' · Open full review for evidence details.')
            read, compare = st.columns(2)
            with read:
                if st.button('Read full review', key=f'read_review_{review_id}', width='stretch'):
                    open_review_reader(row, originals.get(review_id, row['text']), pattern)
            matches = tags.get(review_id, [])
            concern_id = selected_rule['id'] if selected_rule else (matches[0]['id'] if matches else None)
            label = next((c['label'] for c in CONCERNS if c['id'] == concern_id), None)
            with compare:
                st.button('Compare with listing', key=f'compare_review_{review_id}', width='stretch',
                          disabled=not concern_id, on_click=select_review_concern,
                          args=(concern_id,), help=f'Open the {label} listing comparison.' if label else
                          'No screened concern matched this review. Select a concern above to compare manually.')
    previous, indicator, following = st.columns([1, 1, 1])
    with previous:
        st.button('Previous', icon=':material/chevron_left:', key='reviews_previous', on_click=move_review_page, args=(-1,),
                  disabled=page == 0, width='stretch')
    with indicator:
        st.caption(f'Page {page+1} of {pages}')
    with following:
        st.button('Next', icon=':material/chevron_right:', key='reviews_next', on_click=move_review_page, args=(1,),
                  disabled=page == pages-1, width='stretch')
