# Amazon Appliances Listing Review

An interactive Streamlit dashboard that helps an Amazon Appliances category manager identify product listings that need information review and determine which product attributes should be clarified or standardized.

## Find your way around

- **Use the dashboard:** [Live app](https://dso576-amazon-project.streamlit.app/) · [Run locally](#run-the-streamlit-dashboard-locally)
- **Main dashboard script:** [new_dashboard.py](new_dashboard.py) — kept at the root for deployment.
- **Shared dashboard code:** [app/](app/) — analysis, navigation, review display, comparison, and the investigation queue.
- **Project documentation:** [docs/](docs/README.md) — specifications, write-ups, and [audits](docs/README.md#audits).
- **Data preparation and HTML builds:** [scripts/](scripts/README.md)
- **Automated checks:** [tests/](tests/README.md)
- **Original notebooks:** [notebooks/](notebooks/README.md)
- **Data:** [dataset/](dataset/) for source records; [output/](output/) for prepared inputs and the [offline dashboard](output/dashboard.html).
- **Verification evidence:** [verification/](verification/)

`streamlit_app.py` is retained at the root as the older entry point. Use `new_dashboard.py` for the current tab order and connected workflow. Raw and prepared data stay in their existing locations.

## Live app

- **Dashboard:** https://dso576-amazon-project.streamlit.app/
- **Demo video:** [Watch the demo on Google Drive](https://drive.google.com/drive/folders/1zlhh-oQRBWEt0njn5zLXmtwwPXtiAgoO?usp=sharing)

The live dashboard can be opened without signing in.

## Intended user and decision

The intended user is an **Amazon Appliances category manager**. The manager is trying to decide:

1. Which product listings should be prioritized for manual information review?
2. Which listing attributes—such as dimensions, compatibility, installation, instructions, missing parts, noise, or durability—need clearer or more standardized information?
3. What customer-review evidence supports investigating a particular product or attribute?

The dashboard treats low ratings and concern matches as **screening signals**, not proof that a product is defective or that a listing is incorrect. The manager should inspect the review evidence and exact listing text before making a listing change.

## Main dashboard features

- **Overview:** Summarizes review volume, low-rated reviews, reviewed products, metadata coverage, recurring customer concerns, rating mix, concern trends, and products to investigate.
- **Product Review:** Lets the manager select a product and concern, review product-level rating metrics, and compare customer evidence with the exact available listing text.
- **Compare Products:** Choose two products by name, optionally add a third, and compare average ratings, low-rated review shares, review counts, and verified purchases in one table. Explore concerns and rating distributions or open source-preserving reviews in the shared full-review reader. Sidebar filters apply throughout; minimum review counts are under More options.
- **Safety Context:** Provides category-level CPSC recall context. These records are not matched directly to dashboard Parent ASINs and do not mean that a dashboard product was recalled.
- **Global filters:** Rating, review year, verified-purchase status, and product type update the dashboard consistently.
- **Empty-state handling:** Filter combinations with no matching reviews display an explanation and guidance instead of blank charts or errors.

## Run the Streamlit dashboard locally

### Prerequisites

- Python 3.11 or newer
- [`uv`](https://docs.astral.sh/uv/) for dependency management

### Instructions

Clone the repository and enter the project directory:

```bash
git clone https://github.com/dtry19/dso576-project-.git
cd dso576-project-
```

Install the locked dependencies:

```bash
uv sync --frozen
```

Start the current dashboard entry point:

```bash
uv run streamlit run new_dashboard.py
```

Open the local URL printed by Streamlit, normally:

```text
http://localhost:8501
```

To stop the app, press `Ctrl+C` in the terminal.

To check the comparison feature and its integration:

```bash
uv run python -m unittest tests.test_product_comparison tests.test_listing_ui tests.test_review_cards -v
```

## Connected dashboard workflow

The dashboard entry point, `new_dashboard.py`, orders the main tabs as Overview → Product Review → Investigation Queue → Compare Products → Safety Context. In Overview, select a product row and choose **Review this product**; without a row selection, the button opens the displayed top-ranked product. The selected concern and sidebar filters carry forward.

Product Review ends with **Save for investigation**, **Open Investigation Queue**, and **Compare this product**. Comparison starts with that product and concern under the existing filters; its return button keeps the review selection. A saved queue item has **Resume product review**, which restores its saved product, concern, and valid sidebar filters. Unavailable saved filter values reset with an explanation. Saving a changed context preserves the queue item's notes and review status. Queue data remains session-local; download a backup before closing.

Run the workflow checks with `uv run python -m unittest tests.test_dashboard_navigation tests.test_investigation_queue tests.test_product_comparison tests.test_listing_ui tests.test_review_cards -q`.

## Data scope

The dashboard uses a 10,000-review working subset. It extends the original 1,000-review sample with 9,000 additional records from the official source. The original files are preserved. This is a deterministic convenience sample, not a random sample.

Current dashboard sample from the Amazon Reviews 2023 Appliances category:

- **Reviews:** 10,000 review records
- **Review period:** January 20, 2007 through March 17, 2023
- **Reviewed Parent ASINs:** 5,224
- **Listing metadata:** Matching records for all 5,224 reviewed Parent ASINs
- **Safety data:** Prepared CPSC appliance recall records used only as category-level context

Primary data source: [McAuley Lab Amazon Reviews 2023](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023)

Public safety source: [U.S. Consumer Product Safety Commission recalls](https://www.cpsc.gov/Recalls)

Important bundled project files include:

- `dataset/Appliances_sample.jsonl` — original 1,000-review sample
- `dataset/Appliances_10000.jsonl` — expanded raw review sample
- `dataset/Appliances_10000.provenance.json` — source-row references, selection method, and checksums
- `output/Appliances_cleaned_10000.jsonl` — validated cleaned reviews used by the app
- `output/Appliances_10000_50_examples.jsonl` — QA subset for the expanded input
- `output/Appliances_metadata_10000.jsonl` — expanded listing metadata subset
- `output/cpsc_appliance_context.json` — prepared category-level CPSC context

To reproduce the expanded inputs (requires network access):

```bash
uv run python -m scripts.expand_reviews
uv run python -m scripts.prepare_metadata
uv run python -m scripts.build_dashboard
uv run python -m unittest tests.test_analysis tests.test_expanded_data -v
```

`scripts/expand_reviews.py` applies the original notebook's text and UTC timestamp transformations to the expanded sample, then reconciles every cleaned row against its raw source before activating the files. `scripts/prepare_reviews.py` remains the original 1,000-review notebook workflow. Both Streamlit entry points and the HTML builder use the expanded paths in `app/dashboard_data.py`.

## Why we included safety data

We included U.S. Consumer Product Safety Commission (CPSC) recall data to give the category manager more context when reviewing appliance listings. Customer reviews describe individual experiences; the Safety Context view adds official recall information about appliance hazards and remedies, making the dashboard more informative when the user decides which product information deserves closer attention.

The user can explore appliance categories and hazard types, read the recall details, and follow links to official CPSC notices. This context can help the manager identify safety-related questions to investigate and consider whether listing instructions, warnings, or usage information need closer review.

The recall records provide category-level context and are not linked directly to the dashboard's Parent ASINs. They do not establish that a product in the review sample has been recalled or is unsafe. Any product-specific action requires checking the exact product against the official recall notice.

## Interpretation notes

- A **low-rated review** is a one- or two-star review.
- A **Parent ASIN** groups related product variants, such as different sizes, colors, or styles.
- Concern percentages use filtered low-rated reviews as the denominator.
- The concern trend uses the comparable 2017–2022 period; 2023 is incomplete through March 17 and is shown separately.
- Metadata coverage means that a matching listing record is available. It does not guarantee that every field is complete, clear, or historically identical to what a customer saw.

## Current limitations

- The app uses a 10,000-review convenience sample rather than the full Amazon Appliances dataset.
- Many products have only one review in the sample, so product rankings should be treated as investigation leads rather than stable performance estimates.
- Concern detection and listing-information checks use rules and keyword matching; they can miss context, sarcasm, or alternative wording.
- CPSC records are category-level context and are not directly matched to Amazon products.
- The dashboard does not contain sales, traffic, inventory, or stock data. Review activity should not be interpreted as actual product demand.
- Monthly popularity and stock-planning features are not currently implemented. Those decisions would require additional sales or inventory data.

## Submission links

- **Live app:** https://dso576-amazon-project.streamlit.app/
- **GitHub repository:** https://github.com/dtry19/dso576-project-
- **Demo video:** [Watch the demo on Google Drive](https://drive.google.com/drive/folders/1zlhh-oQRBWEt0njn5zLXmtwwPXtiAgoO?usp=sharing)

## Optional public showcase preference

**All members agree.** The team consents to the demo video being featured on the course website or shared publicly as part of the course showcase.

## Review reader

Product Review in `new_dashboard.py` shows compact cards with rating, title, date, purchase verification, helpful-vote count, and a verbatim excerpt. Sort by Most helpful, Newest, or Lowest rating and browse five low-rated reviews per page. Product, concern, filter, and sort changes return to the first page. Read full review opens a scrollable reader with the complete source wording and readable paragraph spacing. Compare with listing selects the review's first screened concern (or the current concern); its tooltip names the concern. Review filters, concern rules, and dashboard totals are unchanged.
