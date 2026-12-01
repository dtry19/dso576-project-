"""Extend the original sample to 10,000 genuine reviews without changing it.

Retain all original records in order, then take the first unseen source records
from the official Appliances release. This is a deterministic convenience sample,
not a random or representative sample of the category.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen

import pandas as pd

from app.appliance_analysis import clean_text, load_reviews
from app.dashboard_data import ROOT, RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS

SOURCE_URL = ('https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/'
              'resolve/main/raw/review_categories/Appliances.jsonl')
BASE = ROOT / 'dataset/Appliances_sample.jsonl'
TARGET = 10_000


def fingerprint(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def prepare():
    original_bytes = BASE.read_bytes()
    rows = [json.loads(line) for line in original_bytes.splitlines() if line.strip()]
    seen = {fingerprint(row) for row in rows}
    provenance = [{'file': str(BASE.relative_to(ROOT)), 'line': n} for n in range(1, len(rows) + 1)]
    request = Request(SOURCE_URL, headers={'User-Agent': 'appliance-listing-review/1.0'})
    with urlopen(request, timeout=60) as response:
        resolved_url = response.url.split("?", 1)[0]
        source_etag = response.headers.get('ETag')
        for line_number, line in enumerate(response, 1):
            row = json.loads(line)
            key = fingerprint(row)
            if key in seen:
                continue
            rows.append(row)
            seen.add(key)
            provenance.append({'file': SOURCE_URL, 'line': line_number})
            if len(rows) == TARGET:
                break
    if len(rows) != TARGET:
        raise ValueError(f'Expected {TARGET:,} records, found {len(rows):,}')
    cleaned = []
    for number, row in enumerate(rows, 1):
        result = dict(row, original_row_number=number)
        for field in ('title', 'text'):
            result[field] = clean_text(row[field])
        result['timestamp'] = pd.to_datetime(row['timestamp'], unit='ms', utc=True).isoformat(timespec='milliseconds')
        cleaned.append(result)
    checked = [0, 1, 3, 5, 97]
    other = pd.Series([i for i in range(len(rows)) if i not in checked]).sample(n=45, random_state=42).tolist()
    qa = [cleaned[i] for i in sorted(checked + other)]
    def write(path, records):
        path.write_text(''.join(json.dumps(r, ensure_ascii=False, allow_nan=False) + '\n' for r in records), encoding='utf-8')
    # Validate all staged files before replacing any active dashboard input.
    with TemporaryDirectory(dir=ROOT / 'output', prefix='expanded-reviews-') as temporary:
        raw, clean, examples = [Path(temporary) / name for name in ('raw.jsonl', 'clean.jsonl', 'qa.jsonl')]
        for path, records in ((raw, rows), (clean, cleaned), (examples, qa)):
            write(path, records)
        frame = load_reviews(clean, raw, examples)
        if BASE.read_bytes() != original_bytes:
            raise ValueError('Original review sample changed during preparation')
        for path, destination in ((raw, RAW_REVIEWS), (clean, CLEAN_REVIEWS), (examples, QA_REVIEWS)):
            path.replace(destination)
    report = {
        'review_count': len(frame), 'base_count': len(original_bytes.splitlines()),
        'added_count': len(rows) - len(original_bytes.splitlines()),
        'selection': 'Original sample, followed by first unseen complete records in official source order; not random',
        'source': SOURCE_URL, 'resolved_source': resolved_url, 'source_etag': source_etag,
        'retrieved_at_utc': datetime.now(timezone.utc).isoformat(),
        'base_sha256': hashlib.sha256(original_bytes).hexdigest(),
        'raw_sha256': hashlib.sha256(RAW_REVIEWS.read_bytes()).hexdigest(),
        'cleaned_sha256': hashlib.sha256(CLEAN_REVIEWS.read_bytes()).hexdigest(),
        'item_asins': int(frame.asin.nunique()), 'parent_asins': int(frame.parent_asin.nunique()),
        'low_rated': int(frame.rating.le(2).sum()), 'verified': int(frame.verified_purchase.sum()),
        'date_start': frame.date.min().isoformat(), 'date_end': frame.date.max().isoformat(),
        'source_rows': provenance,
    }
    RAW_REVIEWS.with_suffix('.provenance.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k not in ('source_rows', 'resolved_source')}, indent=2))


if __name__ == '__main__':
    prepare()
