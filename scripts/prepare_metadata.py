"""Extract project-relevant listing metadata from the official Appliances source.

The 285 MB upstream JSONL is streamed and never stored locally. Only records
whose parent_asin occurs in the bundled review sample are written.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from app.dashboard_data import RAW_REVIEWS as REVIEWS, DEFAULT_METADATA as OUTPUT


ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = (
    "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/"
    "resolve/main/raw/meta_categories/meta_Appliances.jsonl"
)


def reviewed_parents(path: Path = REVIEWS) -> set[str]:
    parents: set[str] = set()
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            row = json.loads(line)
            parent = row.get("parent_asin")
            if not isinstance(parent, str) or not parent.strip():
                raise ValueError(f"{path}: line {line_number}: invalid parent_asin")
            parents.add(parent)
    return parents


def extract(review_path: Path = REVIEWS, output: Path = OUTPUT) -> tuple[int, int, set[str]]:
    parents = reviewed_parents(review_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    found: set[str] = set()
    rows_seen = 0
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": "appliance-listing-review/1.0"})

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                for rows_seen, raw_line in enumerate(response, 1):
                    row = json.loads(raw_line)
                    parent = row.get("parent_asin")
                    if parent not in parents:
                        continue
                    if parent in found:
                        raise ValueError(f"Upstream metadata contains duplicate parent_asin {parent!r}")
                    record = {
                        "parent_asin": parent,
                        "title": row.get("title"),
                        "main_category": row.get("main_category"),
                        "features": row.get("features"),
                        "description": row.get("description"),
                        "details": row.get("details"),
                    }
                    temporary.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
                    found.add(parent)
            missing = parents - found
            if missing:
                raise ValueError(f"Metadata extraction incomplete: {len(missing):,} reviewed parents missing; existing files were preserved")
            os.replace(temporary_path, output)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise

    mapping = {
        "source": SOURCE_URL,
        "extraction_date": datetime.now(timezone.utc).date().isoformat(),
        "fields": {
            "parent_asin": "parent_asin",
            "product_title": "title",
            "product_type": "main_category",
            "features": "features",
            "description": "description",
            "details": "details",
        },
    }
    output.with_suffix(output.suffix + ".mapping.json").write_text(json.dumps(mapping, indent=2) + "\n", encoding="utf-8")
    return rows_seen, len(found), parents - found


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=Path, default=REVIEWS)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    seen, matched, missing = extract(args.reviews, args.output)
    print(f"Scanned {seen:,} upstream records")
    print(f"Saved {matched:,} matching parent records to {args.output}")
    print(f"No metadata record for {len(missing):,} reviewed parents")
