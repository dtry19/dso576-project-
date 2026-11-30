"""Compact, source-preserving review excerpts and reader formatting."""
from __future__ import annotations

import html
from datetime import datetime, timezone
import re

PAGE_SIZE = 5
SORT_OPTIONS = ('Most helpful', 'Newest', 'Lowest rating')


def sort_reviews(rows, order):
    def timestamp(row):
        # The validated ISO timestamps are UTC; numeric conversion handles fractional seconds.
        date = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
        return (date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date).timestamp()
    if order == 'Newest':
        key = lambda r: (-timestamp(r), int(r['original_row_number']))
    elif order == 'Lowest rating':
        key = lambda r: (int(r['rating']), -int(r['helpful_vote']), -timestamp(r), int(r['original_row_number']))
    else:
        key = lambda r: (-int(r['helpful_vote']), -timestamp(r), int(r['original_row_number']))
    return sorted(rows, key=key)


def review_excerpt(text, pattern=None, limit=280):
    """A contiguous source passage, never a generated or rewritten summary."""
    if not text:
        return 'No written review text.'
    if len(text) <= limit:
        return text.strip()
    match = re.search(pattern, text, re.I) if pattern else None
    start = max(0, match.start() - 75) if match else 0
    if start:
        boundary = text.find(' ', start)
        if boundary != -1 and (not match or boundary < match.start()):
            start = boundary + 1
    end = min(len(text), start + limit)
    if end < len(text):
        boundary = text.rfind(' ', start, end)
        if boundary > start:
            end = boundary
    return ('…' if start else '') + text[start:end].strip() + ('…' if end < len(text) else '')


def review_markup(text, pattern=None):
    """Escape content first; highlight at most three source-text matches."""
    parts, offset = [], 0
    matches = list(re.finditer(pattern, text, re.I))[:3] if pattern else []
    for match in matches:
        parts.extend((html.escape(text[offset:match.start()]),
                      f'<mark>{html.escape(match.group())}</mark>'))
        offset = match.end()
    parts.append(html.escape(text[offset:]))
    return ''.join(parts)


def reader_paragraphs(text):
    """Preserve wording; add reading breaks when a source paragraph is very long."""
    text = html.unescape(re.sub(r'<br\s*/?>', '\n', text, flags=re.I))
    result = []
    for block in re.split(r'\n\s*\n', text):
        if not block.strip():
            continue
        if len(block) <= 650:
            result.append(block.strip())
            continue
        group = []
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])', block.strip()):
            group.append(sentence)
            if len(' '.join(group)) >= 500:
                result.append(' '.join(group))
                group = []
        if group:
            result.append(' '.join(group))
    return result
