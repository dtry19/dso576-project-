"""Build a self-contained HTML dashboard with embedded Plotly and validated data."""
import argparse
import json
from pathlib import Path

from plotly.offline import get_plotlyjs
from app.dashboard_data import ROOT, RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS
from app.appliance_analysis import (CONCERNS, load_reviews, load_metadata, join_reviews_metadata,
    tag_concerns, assess_metadata, summarize_scope, rank_listings)


def render_dashboard(metadata_path=None, metadata_label=None, review_paths=None):
    """Validate local inputs and return HTML/report without overwriting a build."""
    root = ROOT
    raw_path, clean_path, qa_path = review_paths or (RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS)
    reviews = load_reviews(clean_path, raw_path, qa_path)
    metadata = load_metadata(metadata_path) if metadata_path is not None else None
    if metadata is not None and metadata_label is not None:
        metadata['path'] = metadata_label
    join_reviews_metadata(reviews, metadata)
    tags = tag_concerns(reviews)
    assessments = assess_metadata(metadata)
    summary = summarize_scope(reviews, tags, metadata, assessments)
    ranking = rank_listings(reviews, tags, metadata, assessments)
    fields = ['original_row_number', 'rating', 'title', 'text', 'asin', 'parent_asin', 'timestamp', 'helpful_vote', 'verified_purchase']
    payload = dict(reviews=reviews[fields].to_dict('records'), tags=tags, concerns=CONCERNS, metadata=metadata,
                   assessments=assessments, expected_summary=summary, expected_ranking=ranking,
                   source=str(Path(raw_path).relative_to(root)), cleaned=str(Path(clean_path).relative_to(root)),
                   start=reviews.date.min().isoformat(), end=reviews.date.max().isoformat())
    # Escape script terminators, HTML metacharacters and Unicode line separators in JSON.
    encoded = json.dumps(payload, ensure_ascii=False).replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    template = (root / 'app/templates/dashboard_template.html').read_text()
    output = template.replace('/*__PLOTLY__*/', get_plotlyjs()).replace('/*__DATA__*/', encoded)
    report = dict(mode='metadata-enabled' if metadata else 'review-only', summary=summary,
                  source_users=int(reviews.user_id.nunique()), item_asins=int(reviews.asin.nunique()),
                  verified=int(reviews.verified_purchase.sum()), date_start=payload['start'], date_end=payload['end'])
    return output, report


def main():
    root = ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', type=Path, help='Explicit local JSONL path with adjacent .mapping.json provenance/field mapping')
    parser.add_argument('--output', type=Path, default=root / 'output/dashboard.html', help='Destination HTML (default: output/dashboard.html)')
    args = parser.parse_args()
    try:
        output, report = render_dashboard(args.metadata)
    except (ValueError, OSError, KeyError) as e:
        parser.exit(1, f'Build failed: {e}\n')
    dest = args.output
    dest.write_text(output, encoding='utf-8')
    print(json.dumps(dict(report, output=str(dest), bytes=dest.stat().st_size), indent=2))


if __name__ == '__main__':
    main()
