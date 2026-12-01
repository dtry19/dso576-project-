# Automated checks

Run all checks from the repository root:

```sh
uv run python -m unittest discover -s tests -t . -v
```

Run an individual group using its package name:

```sh
uv run python -m unittest tests.test_dashboard_navigation -v
```

- `test_analysis.py`, `test_expanded_data.py`: source reconciliation, metrics, metadata, and HTML generation.
- `test_listing_display.py`, `test_listing_ui.py`: safe, readable listing display.
- `test_review_cards.py`: preserved review wording, media references, and the full-review reader.
- `test_product_comparison.py`: product selection, comparison metrics, and evidence.
- `test_investigation_queue.py`: saved products, notes, progress, and backup validation.
- `test_dashboard_navigation.py`: tab order, handoffs, and saved-context restoration.

[Back to the project README](../README.md)
