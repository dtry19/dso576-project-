"""Readable listing evidence without modifying source records or screening inputs."""
from __future__ import annotations

import html
import re


def _highlight(text: str, pattern: str) -> str:
    """Match source text first so highlighting cannot split an HTML entity."""
    parts = []
    offset = 0
    for match in re.finditer(pattern, text, flags=re.I):
        parts.append(html.escape(text[offset:match.start()]))
        parts.append(f"<mark>{html.escape(match.group())}</mark>")
        offset = match.end()
    parts.append(html.escape(text[offset:]))
    return ''.join(parts).replace('\n', '<br>')


def listing_html(value, pattern: str) -> str:
    """Keep list items, detail labels, units, and nested values in source order."""
    if value is None:
        return ''
    if isinstance(value, dict):
        rows = []
        for key, item in value.items():
            content = listing_html(item, pattern)
            if content:
                rows.append(f'<dt><strong>{_highlight(str(key), pattern)}</strong></dt><dd>{content}</dd>')
        return '<dl>' + ''.join(rows) + '</dl>' if rows else ''
    if isinstance(value, list):
        items = [content for item in value if (content := listing_html(item, pattern))]
        return '<ul>' + ''.join(f'<li>{content}</li>' for content in items) + '</ul>' if items else ''
    text = str(value)
    return f'<span style="white-space:pre-wrap">{_highlight(text, pattern)}</span>' if text.strip() else ''
