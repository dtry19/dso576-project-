# Appliance Listing Review

Open `output/dashboard.html` directly in a browser. The HTML includes the full 10,000-review working sample, styles, controls, and Plotly; no server, CDN, API, or credentials are needed. This build uses the review-only workflow because no listing metadata was supplied.

## Reproduce

Run these commands from this repository root:

```sh
uv sync --frozen
uv run python -m scripts.expand_reviews
uv run python -m scripts.prepare_metadata
uv run python -m scripts.build_dashboard
uv run python -m unittest tests.test_analysis tests.test_expanded_data -v
```

`scripts/expand_reviews.py` retains the original 1,000 records and adds 9,000 unseen records in official source order, applies the documented cleaning transformations, and validates all 10,000 rows. It preserves the original files and records source-line references and checksums in `dataset/Appliances_10000.provenance.json`. This is a convenience sample, not a representative random sample. Active paths are defined in `app/dashboard_data.py`.

For the historical 1,000-review workflow, `scripts/prepare_reviews.py` executes every code cell in `notebooks/Jamie Data Cleaning.ipynb` with the repository root as the working directory, without saving over the notebook. It verifies SHA-256 checksums of the notebook and raw source before and after execution. The notebook writes `output/Appliances_cleaned.jsonl` (1,000 reviews) and `output/Appliances_cleaned_50_examples.jsonl` (50 QA rows). Subsequent dashboard builds can skip preparation when those validated files are present. The raw source is `dataset/Appliances_sample.jsonl`.

The first dependency installation needs network access. Opening the completed dashboard does not. Jupyter execution needs permission to open local kernel sockets.

## Controls and interpretation

Rating, review year, and verified-purchase filters share one aggregation path for all cards, charts, ranking, and evidence. Select a concern with the chart, dropdown, or attribute-table button; clear it independently. Search for an exact parent ASIN or select a ranking row to inspect that parent's reviews. Product and concern selections retain the global scope and ranking. Expand reviews to read their full cleaned source text. Table headers sort the ranking, and the table scrolls horizontally within its own region on small screens. Reset restores the full sample and clears selections and sorting.

Without metadata, gap metrics are N/A and every priority is “Not assessable.” The default ranking sorts by low-rated review count, total reviews, and parent ASIN. It supports investigation rather than assertions about product defects or missing listing information. Review titles are never used as product titles. Reviewer identifiers are excluded from the HTML.

## Run the native Streamlit app

```sh
uv sync --frozen
uv run streamlit run streamlit_app.py --server.address localhost
```

Streamlit is included in the locked project environment. Open the local URL printed by Streamlit (normally `http://localhost:8501`). The app renders the filters, cards, Plotly charts, ranking, metadata comparisons, and review evidence natively; it does not embed `output/dashboard.html`. The standalone `output/dashboard.html` remains available as the separate offline deliverable.

The app loads the validated project subset at `output/Appliances_metadata_10000.jsonl` by default. The sidebar's **Optional listing metadata** section can temporarily replace it with another listing JSONL file and its source/field-mapping JSON. Select both files to validate them and enable metadata coverage, concern assessments, titles, product types, and metadata-based priority. Invalid input displays an actionable error. Uploads apply only to the current Streamlit session and do not overwrite source files or the saved `output/dashboard.html`.

Recreate the project subset without storing the 285 MB upstream source:

```sh
uv run python -m scripts.prepare_metadata
```

The script streams McAuley Lab's official Appliances metadata and retains only parent ASINs represented by the bundled review sample.

## Optional listing metadata

The supplied sample has no listing metadata. Do not fetch or infer it from reviews. To use separately documented metadata:

```sh
uv run python -m scripts.build_dashboard --metadata /explicit/local/path/listings.jsonl
```

The metadata must be JSONL, with unique parent records and an adjacent mapping/provenance file, e.g. `listings.jsonl.mapping.json`:

```json
{
  "source": "Describe the actual source",
  "extraction_date": null,
  "fields": {
    "parent_asin": "parent_asin",
    "product_title": "title",
    "product_type": null,
    "features": "features",
    "description": "description",
    "details": "details"
  }
}
```

Use source field names in the mapping. Set a mapping to null if that field is absent from the source schema; keep empty or null values in mapped source fields distinct from unavailable schema fields. `extraction_date` may be null when unknown. Features and descriptions accept strings or lists of strings, details accepts an object, and titles/types accept strings. Invalid metadata fails with an error; it does not silently fall back to review-only mode. Resolve variant conflicts before loading. The builder retains field mappings, metadata path, source, source lines, and structured attributes for traceability. Optional `--output /path/preview.html` changes the destination.

## Verification

See `verification/RESULTS.md` for actual results and limits. To run browser checks on a machine with Google Chrome installed:

```sh
uv run python -m scripts.verify_browser
```

The optional browser test uses Chrome with networking disabled and writes screenshots and its result report under `verification/`. It was **not run successfully in this session** because browser launch permission was declined. Real metadata-enabled analysis is also unvalidated pending a separately supplied metadata file; temporary test fixtures do not establish actual listing quality or validate real metadata inputs.
