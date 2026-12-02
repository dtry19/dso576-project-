# Dashboard UI redesign

The dashboard uses an Amazon-inspired navy, orange, teal, and light-gray palette.

## Workflow

1. **Find products**: shared review filters, customer concern selection, product name/Parent ASIN search, and a product table. No product is selected by default. Select a checkbox to enable Check selected product; click it again to clear the selection.
2. **Check evidence**: the selected product, concern, and filters carry forward. Review excerpts and exact listing wording appear side by side. Full review and video-reference readers remain available. Save a follow-up or compare products.
3. **Saved checks**: existing per-product statuses, notes, JSON backup/restore, CSV export, and saved-context restoration remain available. Session-only persistence is unchanged.
4. **Compare products**: retains the two/three-product comparison and evidence controls.
5. **Recall reference**: keeps CPSC category context separate from product evidence.

Trend and rating-mix charts are retained in More analysis. Listing mapping and data-quality explanations are secondary disclosures. Global sample cards describe the filtered review sample before concern selection.

Long product names scroll inside their cells by wheel, horizontal swipe, keyboard, or pointer drag. This does not select the product or move the numeric columns. The custom table renders a window of rows to keep the full 5,224-product sample responsive.

## Implementation

- `new_dashboard.py`: application layout and view coordination.
- `app/workspace.css` and `.streamlit/config.toml`: shared theme.
- `app/product_table.py`, `.js`, `.css`: scrollable product table with stable Parent ASIN selection.
- Existing investigation, comparison, and review-reader modules retain their domain behavior.

Uses Streamlit 1.67 or newer for the components v2 API and JavaScript-enabled HTML used for route focus/scroll restoration. Install with `uv sync --frozen`, then run `uv run streamlit run new_dashboard.py`.

Includes the metadata completeness and validation fixes from `0374ce2`. Source data files are unchanged; missing listing content is not inferred. A matching listing record does not guarantee populated listing fields.

Validation: `uv run python -m unittest discover -s tests -v`. Automated tests supplement browser checks; they are not a user study.
