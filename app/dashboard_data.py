"""Shared paths for the dashboard's current 10,000-review working sample."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_REVIEWS = ROOT / 'dataset/Appliances_10000.jsonl'
CLEAN_REVIEWS = ROOT / 'output/Appliances_cleaned_10000.jsonl'
QA_REVIEWS = ROOT / 'output/Appliances_10000_50_examples.jsonl'
DEFAULT_METADATA = ROOT / 'output/Appliances_metadata_10000.jsonl'
