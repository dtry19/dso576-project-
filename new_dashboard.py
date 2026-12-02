"""Native Streamlit experience for the Appliance Listing Review workflow."""
from __future__ import annotations

import html
import hashlib
import re
import pickle
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.investigation_queue import render_save_button, render_investigation_queue, reset_queue_view
from app.listing_display import listing_html
from app.review_cards_ui import render_review_cards
from app.product_comparison import COMPARISON_STATE_KEYS, render_comparison
from app.product_table import render_product_table
from app.dashboard_data import RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS, DEFAULT_METADATA
from app.dashboard_navigation import (
    TAB_KEY, TAB_ORDER, go_to_tab, review_product, compare_product, open_queue,
    resume_investigation, apply_saved_context,
)

from app.appliance_analysis import (
    CONCERNS,
    assess_metadata,
    get_listing_evidence,
    join_reviews_metadata,
    load_metadata,
    metadata_category_label,
    metadata_missing_fields,
    load_reviews,
    rank_listings,
    summarize_scope,
    tag_concerns,
)

# Hash nested records exactly, including list-valued columns.
def data_digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()

DATA_HASHES = {pd.DataFrame: data_digest, dict: data_digest, list: data_digest}
assess_metadata = st.cache_data(show_spinner=False, max_entries=8, hash_funcs=DATA_HASHES)(assess_metadata)
summarize_scope = st.cache_data(show_spinner=False, max_entries=12, hash_funcs=DATA_HASHES)(summarize_scope)
rank_listings = st.cache_data(show_spinner=False, max_entries=12, hash_funcs=DATA_HASHES)(rank_listings)

ROOT = Path(__file__).resolve().parent
CPSC_CONTEXT = ROOT / "output" / "cpsc_appliance_context.json"

AMAZON_DATA_URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023"
CPSC_DATA_URL = "https://www.cpsc.gov/Recalls"

NAVY = "#131a22"
SLATE = "#232f3e"
ORANGE = "#ff9900"
BLUE = "#007185"
PALE = "#f4f5f7"
INK = "#232f3e"
MUTED = "#667085"
ACCENT = "#ff9900"

st.set_page_config(
    page_title="Appliance Listing Review",
    page_icon=":material/fact_check:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.html((ROOT / "app" / "workspace.css").read_text())

# Keep selections across views even when their controls are not rendered.
# Buttons and chart event state are read-only; only persist editable selections.
_persistent_keys = {
    "parent", "concern", "overview_concern", "review_sort",
    "review_cards_scope", "review_cards_page", *COMPARISON_STATE_KEYS,
}
for _key in list(st.session_state):
    if _key in _persistent_keys or _key.startswith("iq_form_"):
        st.session_state[_key] = st.session_state[_key]



@st.cache_data(show_spinner="Validating review data…")
def load_review_data(raw_path: Path, clean_path: Path, qa_path: Path) -> pd.DataFrame:
    return load_reviews(clean_path, raw_path, qa_path)


@st.cache_data(show_spinner=False)
def load_cpsc_context() -> dict | None:
    if not CPSC_CONTEXT.is_file():
        return None
    import json

    return json.loads(CPSC_CONTEXT.read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False, hash_funcs=DATA_HASHES)
def build_concern_tags(reviews: pd.DataFrame) -> dict:
    return tag_concerns(reviews)


def upload_metadata(records, mapping):
    if records is None and mapping is None:
        sidecar = DEFAULT_METADATA.with_suffix(DEFAULT_METADATA.suffix + ".mapping.json")
        if not DEFAULT_METADATA.exists() and not sidecar.exists():
            return None
        try:
            return load_metadata(DEFAULT_METADATA)
        except (ValueError, OSError, KeyError) as error:
            st.error(f"Default listing information could not be loaded: {error}")
            return None
    if records is None or mapping is None:
        st.warning("Select both the listing-information file and its field-mapping file.")
        return None
    try:
        with TemporaryDirectory(prefix="appliance-metadata-") as tmp:
            path = Path(tmp) / "uploaded-listings.jsonl"
            path.write_bytes(records.getvalue())
            path.with_suffix(".jsonl.mapping.json").write_bytes(mapping.getvalue())
            result = load_metadata(path)
            result["path"] = f"Uploaded file: {records.name}"
            return result
    except (ValueError, OSError, KeyError) as error:
        st.error(f"Listing information was not loaded: {error}")
        return None


def fmt_percent(value) -> str:
    return "N/A" if value is None or pd.isna(value) else f"{value * 100:.1f}%"


FRIENDLY_STATUS = {
    "Available evidence": "Topic mentioned in the listing",
    "Potential information gap": "Relevant information not found",
    "Manual review needed": "Some listing fields are unavailable",
}

FRIENDLY_PRIORITY = {
    "No gap signal under these rules": "No concern-supported signal",
    "Not assessable": "Needs more information",
}


def friendly_status(status: str) -> str:
    return FRIENDLY_STATUS.get(status, status)


def friendly_priority(priority: str) -> str:
    return FRIENDLY_PRIORITY.get(priority, priority)


def evidence_strength(review_count: int) -> tuple[str, str]:
    if review_count >= 3:
        return "Stronger evidence", "stronger"
    if review_count == 2:
        return "Some evidence", ""
    return "Limited evidence", "limited"


def product_brand(listing: dict | None) -> str | None:
    if not listing or not isinstance(listing.get("details"), dict):
        return None
    details = listing["details"]
    return details.get("Brand") or details.get("Manufacturer")


def display_title(value) -> str:
    """Repair the one legacy registered-mark artifact present in the source titles."""
    return str(value or "").replace("174;", "®").strip()


def product_label(parent: str, metadata_lookup: dict[str, dict]) -> str:
    listing = metadata_lookup.get(parent, {})
    title = display_title(listing.get("product_title"))
    return f"{title} · {parent}" if title else parent


def cpsc_hazard_group(record: dict) -> str:
    text = " ".join(
        [record.get("Title", "")]
        + [item.get("Name", "") for item in record.get("Hazards", [])]
    ).lower()
    groups = (
        ("Fire / overheating", ("fire", "overheat", "thermal")),
        ("Burn", ("burn", "scald")),
        ("Electric shock", ("shock", "electrocution")),
        ("Carbon monoxide", ("carbon monoxide",)),
        ("Laceration", ("laceration", "cut hazard")),
        ("Entrapment", ("entrap",)),
    )
    return next((label for label, terms in groups if any(term in text for term in terms)), "Other")


def listing_text(value) -> str:
    """Convert structured listing content using the analysis contract."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(part for item in value if (part := listing_text(item)))
    if isinstance(value, dict):
        return " ".join(
            f"{key}: {part}" for key, item in value.items() if (part := listing_text(item))
        )
    return str(value)


def highlighted(value: str, pattern: str) -> str:
    """Escape source text, then mark concern terms without altering the source."""
    escaped = html.escape(value)
    return re.sub(pattern, lambda match: f"<mark>{match.group(0)}</mark>", escaped, flags=re.I)


def clear_concern() -> None:
    st.session_state["concern"] = "All concerns"


def select_chart_concern() -> None:
    points = st.session_state.get("concern_chart", {}).get("selection", {}).get("points", [])
    if points and points[0].get("y") in {item["label"] for item in CONCERNS}:
        st.session_state["concern"] = points[0]["y"]


def filtered_reviews(reviews: pd.DataFrame, rating: str, year: str, verified: str, product_type: str, metadata) -> pd.DataFrame:
    scope = reviews
    if rating == "1–2 stars":
        scope = scope[scope.rating.le(2)]
    elif rating != "All ratings":
        scope = scope[scope.rating.eq(int(rating[0]))]
    if year != "All years":
        scope = scope[scope.date.dt.year.eq(int(year))]
    if verified == "Verified only":
        scope = scope[scope.verified_purchase]
    elif verified == "Not verified":
        scope = scope[~scope.verified_purchase]
    if metadata and product_type != "All product types":
        lookup = {row["parent_asin"]: (row.get("product_type") or "Unknown / unavailable") for row in metadata["records"]}
        labels = scope.parent_asin.map(lambda parent: lookup.get(parent, "Unknown / unavailable"))
        scope = scope[labels.eq(product_type)]
    return scope.copy()


try:
    reviews = load_review_data(RAW_REVIEWS, CLEAN_REVIEWS, QA_REVIEWS)
except (ValueError, OSError) as error:
    st.error(f"Review data could not be loaded: {error}")
    st.stop()

tags = build_concern_tags(reviews)
cpsc_context = load_cpsc_context()

st.markdown('<div class="workspace-brand"><span class="brand-symbol">a<span>r</span></span><div>Appliance Review<small>Customer evidence workspace</small></div><span class="local-badge">LOCAL REVIEW · LATEST FEATURES</span></div>', unsafe_allow_html=True)
with st.container(key="workspace_heading"):
    heading, settings = st.columns([5, 1.5], vertical_alignment="center")
    with heading:
        view_titles = {"Overview": ("Find what needs a closer look.", "Explore customer concerns, choose a product, and follow the evidence."), "Product Review": ("From concern to evidence.", "Read customer feedback beside the product listing before deciding what to check."), "Investigation Queue": ("Keep the next step clear.", "Track saved products, record your next action, and keep your progress together."), "Compare Products": ("Compare with context.", "Put ratings and customer concerns side by side under the same filters."), "Safety Context": ("Check the official context.", "Explore category-level recall records separately from customer review evidence.")}
        view_title, view_subtitle = view_titles.get(st.session_state.get(TAB_KEY), view_titles["Overview"])
        st.markdown(f'<div class="workspace-intro"><p class="eyebrow">FROM FEEDBACK TO FOLLOW-UP</p><h1>{view_title}</h1><p>{view_subtitle}</p></div>', unsafe_allow_html=True)
    with settings:
        data_sources = st.popover("Data & sources", icon=":material/info:", width="stretch")
        with data_sources:
            st.write("**About this workspace**")
            st.write(f"{len(reviews):,} reviews · {reviews.parent_asin.nunique():,} product groups")
            st.caption(f"Historical sample: {reviews.date.min():%b %Y}–{reviews.date.max():%b %Y}. This is a sample, not the full marketplace.")
            st.markdown(f"[Amazon review dataset]({AMAZON_DATA_URL}) · [Official CPSC recalls]({CPSC_DATA_URL})")
            st.caption("A product group combines related variants. Recall records provide category context and are not matched to these products.")
            with st.expander("Use a different listing file"):
                st.caption("Advanced: provide both the product listing records and the field mapping.")
                records_upload = st.file_uploader("Listing records", type=["jsonl"], key="metadata_records")
                mapping_upload = st.file_uploader("Field mapping", type=["json"], key="metadata_mapping")
metadata = upload_metadata(records_upload, mapping_upload)
assessments = assess_metadata(metadata)
if metadata:
    with data_sources:
        st.caption("A matching listing record does not guarantee complete fields. Missing source text has not been inferred.")
        no_text = sum(len(metadata_missing_fields(row)) == 3 for row in metadata['records'])
        if no_text:
            st.warning(f"{no_text:,} listing records have no features, description, or details. Their listing gaps cannot be assessed.")
rating_options = ["All ratings", "1–2 stars", "1 star", "2 stars", "3 stars", "4 stars", "5 stars"]
year_options = ["All years"] + [str(year) for year in sorted(reviews.date.dt.year.unique(), reverse=True)]
verified_options = ["All purchases", "Verified only", "Not verified"]
types = sorted({(row.get("product_type") or "Unknown / unavailable").strip() for row in metadata["records"]}) if metadata and metadata["available"].get("product_type") else []
apply_saved_context(st.session_state,
                    {"rating": rating_options, "year": year_options, "verified": verified_options,
                     "product_type": ["All product types", *types]},
                    {item["id"]: item["label"] for item in CONCERNS})
with st.container(key="global_filters", border=True):
    with st.container(key="filter_actions"):
        filter_heading, reset = st.columns([5, 1], vertical_alignment="center")
        with filter_heading:
            st.markdown("**Your review sample**")
            st.caption("These filters apply to products, evidence, comparisons, and saved-check counts.")
        with reset:
            if st.button("Reset view", icon=":material/restart_alt:", width="stretch"):
                for key in ("rating", "year", "verified", "product_type", "concern", "overview_concern", "parent", *COMPARISON_STATE_KEYS, TAB_KEY, "workflow_restore", "workflow_notice", "product_search"):
                    st.session_state.pop(key, None)
                for key in list(st.session_state):
                    if key.startswith("overview_ranking_"):
                        st.session_state.pop(key, None)
                reset_queue_view()
                st.rerun()
    with st.container(key="filter_fields"):
        f1, f2, f3, f4 = st.columns(4)
        year_filter = f1.selectbox("Review year", year_options, key="year")
        verified_filter = f2.selectbox("Purchase status", verified_options, key="verified", help="Verified means Amazon marked the purchase as verified; it does not verify the claim in a review.")
        product_type_filter = f3.selectbox(metadata_category_label(metadata) if metadata else "Source category", ["All product types", *types], key="product_type", help="Categories come from the source listing data and may be broad.")
        rating_filter = f4.selectbox("Review rating", rating_options, key="rating")

scope = filtered_reviews(reviews, rating_filter, year_filter, verified_filter, product_type_filter, metadata)
linked_scope = join_reviews_metadata(scope, metadata)
summary = summarize_scope(linked_scope, tags, metadata, assessments)
ranking = rank_listings(linked_scope, tags, metadata, assessments)
metadata_lookup = {row["parent_asin"]: row for row in metadata["records"]} if metadata else {}


concern_labels = {item["id"]: item["label"] for item in CONCERNS}
concern_options = ["All concerns"] + [item["label"] for item in CONCERNS]
selected_concern_label = st.session_state.get("concern", "All concerns")
selected_concern = next(
    (key for key, label in concern_labels.items() if label == selected_concern_label), None
)
selected_rule = next(
    (item for item in CONCERNS if item["id"] == selected_concern), None
)
parent_options = [row["parent_asin"] for row in ranking]

notice = st.session_state.pop("workflow_notice", None)
if notice:
    st.info(notice)
NAV_LABELS = {"Overview": "1  Find products", "Product Review": "2  Check evidence", "Investigation Queue": "3  Saved checks", "Compare Products": "Compare products", "Safety Context": "Recall reference"}
active_view = st.segmented_control("Workspace", TAB_ORDER, format_func=lambda value: NAV_LABELS[value], default=None if TAB_KEY in st.session_state else "Overview", key=TAB_KEY, label_visibility="collapsed", width="stretch") or "Overview"
if st.session_state.get("_rendered_view") != active_view:
    # Static local code only: route changes start at the page heading.
    st.html(f'<span hidden>{active_view}</span>' + """<script>(() => {
      const app = document.querySelector('[data-testid="stApp"]');
      const restoreStart = () => requestAnimationFrame(() => requestAnimationFrame(() => {
        const main = document.querySelector('[data-testid="stMain"]');
        if (main) main.scrollTo({top: 0, behavior: 'instant'});
        const title = document.querySelector('.workspace-intro h1');
        if (title) { title.setAttribute('tabindex', '-1'); title.focus({preventScroll: true}); }
      }));
      if (!app || app.getAttribute('data-test-script-state') === 'notRunning') restoreStart();
      else {
        const observer = new MutationObserver(() => {
          if (app.getAttribute('data-test-script-state') === 'notRunning') {
            observer.disconnect(); restoreStart();
          }
        });
        observer.observe(app, {attributes: true, attributeFilter: ['data-test-script-state']});
      }
    })();</script>""", unsafe_allow_javascript=True)
    st.session_state["_rendered_view"] = active_view

if active_view == "Overview":
    st.caption("Filtered sample · these totals apply before choosing a customer concern.")
    with st.container(key="overview_metrics"):
        card1, card2, card3, card4 = st.columns(4)
        card1.metric("Reviews", f"{summary['reviews']:,}", help="Review rows under the active review filters.")
        card2.metric("Low-rated reviews", f"{summary['low']:,}", fmt_percent(summary["low_share"]), delta_color="off", delta_arrow="off", help="1–2-star reviews divided by all filtered reviews.")
        card3.metric("Products", f"{summary['parents']:,}", help="Distinct parent products represented in the filtered reviews.")
        coverage = "Not supplied" if metadata is None else fmt_percent(summary["metadata_share"])
        detail = None if metadata is None else f"{summary['matched']:,} of {summary['parents']:,} products"
        card4.metric("Listing coverage", coverage, detail, delta_color="off", delta_arrow="off", help="Share of reviewed products with a matching listing record.")

    if scope.empty:
        st.warning("No reviews match these filters. Controls remain available so you can broaden the scope.")
    singleton_count = int(scope.groupby("parent_asin").size().eq(1).sum()) if not scope.empty else 0
    st.info(
        f"**Read sample sizes before acting:** {singleton_count:,} of {summary['parents']:,} products "
        "have only one review under the active filters. Priority is a screening signal, not proof of listing quality."
    )

    st.markdown("### Where should you look first?")
    st.caption("Choose a customer concern to narrow the product list, or explore all products. Counts are based on 1–2-star reviews.")
    left, right = st.columns([1, 2.5], gap="large")
    with left:
        st.markdown("#### Customer concerns")
        def pick_overview_concern():
            st.session_state["concern"] = st.session_state["overview_concern"]
        st.session_state["overview_concern"] = selected_concern_label
        st.selectbox("Focus on a concern", concern_options, key="overview_concern", on_change=pick_overview_concern)

        st.markdown('<p class="section-note">Choose from the list or click a bar. A review can mention more than one concern.</p>', unsafe_allow_html=True)
        counts = [summary["concerns"][item["id"]] for item in CONCERNS]
        concern_fig = go.Figure(go.Bar(
            x=counts,
            y=[item["label"] for item in CONCERNS],
            orientation="h", marker_color=[ACCENT if not selected_concern or item["id"] == selected_concern else "#dce3e9" for item in CONCERNS],
            text=[f"{count} · {count / summary['low'] * 100:.1f}%" if summary["low"] else "0 · N/A" for count in counts],
            textposition="outside", cliponaxis=False, textfont=dict(size=10), hovertemplate="%{y}: %{x} reviews<extra></extra>",
        ))
        concern_fig.update_layout(
            height=320,
            margin=dict(l=10, r=75, t=12, b=55),
            paper_bgcolor="white",
            plot_bgcolor="white",
            xaxis=dict(title="Supporting reviews", automargin=True, range=[0, max(max(counts), 1) * 1.6]),
            yaxis=dict(autorange="reversed", automargin=True),
            font=dict(color=INK, size=12),
            showlegend=False,
        )
        st.plotly_chart(concern_fig, width="stretch", config={"displayModeBar": False}, key="concern_chart", on_select=select_chart_concern, selection_mode="points")

        trend_concern = selected_concern or max(
            summary["concerns"], key=summary["concerns"].get
        )
        trend_rule = next(item for item in CONCERNS if item["id"] == trend_concern)
        trend_low = scope[scope.rating.le(2)].copy()
        trend_rows = []
        for year in range(2017, 2023):
            year_reviews = trend_low[trend_low.date.dt.year.eq(year)]
            denominator = len(year_reviews)
            supporting = sum(
                any(tag["id"] == trend_concern for tag in tags[int(row_number)])
                for row_number in year_reviews.original_row_number
            )
            trend_rows.append({
                "year": year,
                "supporting": supporting,
                "low_rated": denominator,
                "share": supporting / denominator * 100 if denominator else None,
                "low_sample": denominator < 5,
            })
        trend_points = [row for row in trend_rows if row["low_rated"]]
        partial_2023 = trend_low[trend_low.date.dt.year.eq(2023)]
        partial_support = sum(
            any(tag["id"] == trend_concern for tag in tags[int(row_number)])
            for row_number in partial_2023.original_row_number
        )
        trend_fig = None
        if trend_points:
            selection_note = (
                "Highest-volume concern; click a concern bar above to change"
                if selected_concern is None
                else "Selected concern"
            )
            trend_subtitle = (
                f"{selection_note} · 2017–2022 comparable period</sup><br><sup>"
                f"2023 excluded: partial through {reviews.date.max():%b %d} · {partial_support:,} of {len(partial_2023):,} supporting"
            )
            trend_fig = go.Figure(go.Scatter(
                x=[row["year"] for row in trend_points],
                y=[row["share"] for row in trend_points],
                mode="lines+markers",
                line=dict(color=BLUE, width=3),
                marker=dict(
                    size=10,
                    color=[ORANGE if row["low_sample"] else BLUE for row in trend_points],
                    line=dict(color="white", width=1),
                ),
                customdata=[
                    [row["supporting"], row["low_rated"], "Low sample" if row["low_sample"] else ""]
                    for row in trend_points
                ],
                hovertemplate=(
                    "%{x}: %{customdata[0]} of %{customdata[1]} low-rated reviews "
                    "(%{y:.1f}%) %{customdata[2]}<extra></extra>"
                ),
            ))
            trend_fig.update_layout(
                height=440,
                margin=dict(l=65, r=25, t=106, b=55),
                paper_bgcolor="white",
                plot_bgcolor="white",
                title=dict(
                    text=f"<b>{trend_rule['label']} concern trend</b><br><sup>{trend_subtitle}</sup>",
                    x=0.01,
                    xanchor="left",
                    font=dict(size=18),
                ),
                xaxis=dict(title="Review year", dtick=1, tickangle=0),
                yaxis=dict(title="Share of low-rated reviews", ticksuffix="%", range=[0, 100]),
                showlegend=False,
                font=dict(color=INK, size=12),
            )
            if any(row["low_sample"] for row in trend_points):
                trend_fig.add_annotation(
                    text="Orange markers = fewer than five low-rated reviews",
                    x=0,
                    y=-0.19,
                    xref="paper",
                    yref="paper",
                    xanchor="left",
                    showarrow=False,
                    font=dict(size=11, color="#697386"),
                )

        rating_labels = ["1–2 stars", "3 stars", "4–5 stars"]
        share_fig = go.Figure(go.Pie(labels=rating_labels, values=summary["ratings"], hole=.62, marker_colors=[ORANGE, "#7a8da5", BLUE], sort=False))
        share_fig.update_traces(textinfo="percent", hovertemplate="%{label}: %{value} reviews (%{percent})<extra></extra>")
        share_fig.update_layout(
            height=440,
            margin=dict(l=15, r=15, t=88, b=70),
            title=dict(
                text="<b>Rating mix</b><br><sup>Active filtered reviews</sup>",
                x=0.01,
                xanchor="left",
                font=dict(size=18),
            ),
            paper_bgcolor="white",
            showlegend=True,
            legend=dict(orientation="h", y=-.12, x=0.5, xanchor="center"),
            font=dict(color=INK, size=12),
        )


    with right:
        st.markdown("#### Products to check")
        query = st.text_input("Search products", placeholder="Search product names…", key="product_search", icon=":material/search:", help="Search by product name. You can also paste a Parent ASIN: the Amazon product-group ID shown in product details.")
        matching_parents = set(scope.parent_asin)
        if selected_concern:
            matching_parents = {row.parent_asin for row in scope.itertuples() if any(t["id"] == selected_concern for t in tags[int(row.original_row_number)])}
        display_ranking = [r for r in ranking if r["parent_asin"] in matching_parents and (not query.strip() or query.casefold().strip() in (str(metadata_lookup.get(r["parent_asin"], {}).get("product_title", "")) + " " + r["parent_asin"]).casefold())]
        overview_parents = [r["parent_asin"] for r in display_ranking]
        st.caption(f"{len(display_ranking):,} products · {selected_concern_label} · select a row to choose a product")
        st.markdown('<p class="section-note">Scroll or drag a long product name to read it. Select a product using the box on the left, then check its evidence.</p>', unsafe_allow_html=True)
        ranking_rows = []
        for row in display_ranking:
            listing = metadata_lookup.get(row["parent_asin"], {})
            strength, _ = evidence_strength(row["total"])
            ranking_rows.append({
                "Product": display_title(listing.get("product_title")) or "Product name unavailable",
                "Reviews": row["total"],
                "Concern reviews": sum(1 for i in scope.loc[scope.parent_asin.eq(row["parent_asin"]), "original_row_number"] if any(t["id"] == selected_concern for t in tags[int(i)])) if selected_concern else None,
                "Low-rated": row["low"],
                "Reviews to check": row["gap_count"],
                "Product ID": row["parent_asin"],
                "Priority": friendly_priority(row["priority"]),
            })
        table_key = hashlib.sha256(repr((overview_parents, selected_concern, rating_filter, year_filter, verified_filter, product_type_filter)).encode()).hexdigest()[:12]
        parent_to_review = render_product_table(ranking_rows, key=f"overview_ranking_{table_key}", concern_selected=bool(selected_concern))
        if overview_parents:
            st.button("Check selected product", key="workflow_review_product", type="primary", width="stretch",
                      on_click=review_product, args=(parent_to_review, selected_concern_label), icon=":material/arrow_forward:", disabled=parent_to_review is None, help="Choose a product using the box on the left." if parent_to_review is None else None)
        else:
            st.info("No products match this search and concern. Clear the search, choose All concerns, or broaden the filters.")
        st.caption("Priority considers all concerns for each product. Concern reviews count only the selected topic. These signals need manual checking; they do not confirm defects or missing facts.")

    with st.expander("How customer concerns relate to listing information"):
        st.markdown('<div class="step"><span>2</span> Understand listing information</div>', unsafe_allow_html=True)
        st.subheader("Listing information check")
        if selected_rule:
            support_count = summary["concerns"][selected_concern]
            support_share = support_count / summary["low"] if summary["low"] else None
            st.info(f"**{selected_rule['label']} → {selected_rule['attribute']}**  \n{support_count:,} supporting low-rated reviews · {fmt_percent(support_share)} of filtered low-rated reviews")
            st.button("Clear selected concern", key="clear_concern", on_click=clear_concern, width="stretch")
        else:
            st.caption("Select a concern bar or use the selector in Product Review.")
        if metadata is None:
            st.warning("Listing information is not supplied, so product-page comparisons are unavailable.")
        else:
            coverage_rows = []
            for field, label in (("product_title", "Listing title"), ("features", "Features"), ("description", "Description"), ("details", "Details")):
                value = summary["coverage"][field]
                coverage_rows.append({"Field": label, "Coverage": "Source field unavailable" if not metadata["available"][field] else fmt_percent(value)})
            with st.expander("Data quality details"):
                st.write(f"**Listings with information:** {summary['matched']:,} of {summary['parents']:,} reviewed products")
                st.dataframe(pd.DataFrame(coverage_rows), hide_index=True, width="stretch")
                st.caption("Field coverage uses matched products as its denominator. Populated fields contain text, without guaranteeing clarity or accuracy. Empty source fields have not been filled or inferred.")
            shown_concerns = [selected_rule] if selected_rule else CONCERNS
            comparison = pd.DataFrame([{
                "Customer concern": item["label"],
                "Listing information to check": item["attribute"],
                "Where the app looks": "Features · Description · Details",
            } for item in shown_concerns])
            st.dataframe(comparison, hide_index=True, width="stretch", height=300)

    with st.expander("More analysis · concern trends and rating mix"):
        trend_column, rating_column = st.columns([2.15, 1], gap="large")
        with trend_column:
            if trend_fig is None:
                st.subheader(f"{trend_rule['label']} concern trend")
                st.info("No low-rated reviews are available for the comparable 2017–2022 period under these filters.")
            else:
                st.plotly_chart(
                    trend_fig,
                    width="stretch",
                    config={"displayModeBar": False},
                    key="concern_trend",
                )
        with rating_column:
            st.plotly_chart(
                share_fig,
                width="stretch",
                config={"displayModeBar": False},
                key="rating_mix",
            )

if active_view == "Product Review":
    st.subheader("Check the evidence")
    st.caption("Read the customer concern beside the listing wording. Then save a next action or compare another product.")
    st.button("Back to products", icon=":material/arrow_back:", key="workflow_back_overview", on_click=go_to_tab, args=("Overview",))
    st.caption("Select by product name. The Parent ASIN remains visible as the stable group identifier for related variants.")
    if not parent_options:
        selected_parent = None
        st.info("No reviewed products are available under these filters.")
    else:
        if st.session_state.get("parent") is not None and st.session_state["parent"] not in parent_options:
            st.info("The selected product has no reviews under these filters. Choose another product or broaden the filters.")
            st.session_state["parent"] = None
        controls1, controls2 = st.columns([1.6, 1])
        with controls1:
            selected_parent = st.selectbox("Product", parent_options, index=None, placeholder="Choose a product…", format_func=lambda parent: product_label(parent, metadata_lookup), key="parent")
        with controls2:
            selected_concern_label = st.selectbox("Customer concern", concern_options, key="concern")
        selected_concern = next((key for key, label in concern_labels.items() if label == selected_concern_label), None)
        selected_rule = next((item for item in CONCERNS if item["id"] == selected_concern), None)

    if not selected_parent and parent_options:
        st.info("No product selected. Choose one above or select a product in Find products.")

    if selected_parent:
        evidence = get_listing_evidence(selected_parent, linked_scope, tags, metadata, selected_concern)
        listing = evidence["listing"]
        if listing and (missing_fields := metadata_missing_fields(listing)):
            if len(missing_fields) == 3:
                st.warning("This product has no features, description, or details in the source. Its listing gaps cannot be assessed; retrieve the listing text before drawing a conclusion.")
            else:
                st.info("Source content unavailable for this product: " + ", ".join(missing_fields) + ". The assessment only uses the supplied text.")
        title = display_title(listing.get("product_title")) if listing else None
        brand = product_brand(listing)
        product_type = listing.get("product_type") if listing else None
        strength, strength_class = evidence_strength(evidence["total"])
        item_asins = sorted(set(scope.loc[scope.parent_asin.eq(selected_parent), "asin"]))
        st.markdown(
            f'<div class="product-card"><h3>{html.escape(title or "Product name unavailable")}</h3>'
            f'<p class="product-meta">{html.escape(" · ".join(value for value in (brand, product_type) if value) or "Product details unavailable")}</p>'
            f'<p class="product-meta"><b>Amazon Parent ASIN:</b> {html.escape(selected_parent)} · groups {len(item_asins):,} reviewed item variant(s)</p>'
            f'<span class="badge {strength_class}">{strength}</span><span class="badge">{evidence["total"]:,} reviews in sample</span></div>',
            unsafe_allow_html=True,
        )
        with st.expander("What is a Parent ASIN?"):
            st.write("A Parent ASIN groups related item variants such as different sizes, colors, or styles. Signals shown here describe the group; they do not prove that every variant has the same issue.")
            st.caption("Item ASINs represented under the active filters: " + ", ".join(item_asins))

        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Filtered reviews", f"{evidence['total']:,}")
        low_share = evidence["low"] / evidence["total"] if evidence["total"] else None
        e2.metric("Low-rated", f"{evidence['low']:,}", fmt_percent(low_share), delta_color="off", delta_arrow="off")
        e3.metric("Average rating", "N/A" if evidence["average"] is None else f"{evidence['average']:.1f} ★")
        verified_share = evidence["verified"] / evidence["total"] if evidence["total"] else None
        e4.metric("Verified purchases", f"{evidence['verified']:,}", fmt_percent(verified_share), delta_color="off", delta_arrow="off")

        if evidence["total"] < 3:
            st.warning(f"Only {evidence['total']:,} review(s) support this product-level view. Treat the result as a lead for investigation, not a stable trend.")

        if selected_concern:
            matching_reviews = [row for row in evidence["reviews"] if row["rating"] <= 2]
            st.markdown(f"### {selected_rule['label']} evidence comparison")
            if not matching_reviews:
                card_class, headline = "missing", "No supporting customer reviews"
                interpretation = "No low-rated reviews for this product mention this concern under the active filters."
                recommendation = "Broaden the filters or choose another concern before reviewing the listing text."
            elif listing and selected_parent in assessments:
                assessment = assessments[selected_parent]["concerns"][selected_concern]
                status, headline = assessment["status"], friendly_status(assessment["status"])
                if status == "Available evidence":
                    card_class = "found"
                    interpretation = f"{len(matching_reviews):,} of {evidence['low']:,} low-rated reviews mention {selected_rule['label'].lower()}. Related wording also appears in the listing."
                    recommendation = f"Check whether the existing {selected_rule['attribute'].lower()} text clearly answers the concern and is accurate."
                elif status == "Potential information gap":
                    card_class = "review"
                    interpretation = f"{len(matching_reviews):,} of {evidence['low']:,} low-rated reviews mention {selected_rule['label'].lower()}, but related wording was not found in the current listing fields."
                    recommendation = f"Check whether {selected_rule['attribute'].lower()} information should be added or clarified."
                else:
                    card_class = "missing"
                    interpretation = f"{len(matching_reviews):,} of {evidence['low']:,} low-rated reviews mention {selected_rule['label'].lower()}, but not all listing fields were available."
                    recommendation = "Retrieve the missing listing fields before drawing a conclusion."
            else:
                card_class, headline = "missing", "Listing information unavailable"
                interpretation = "Customer evidence exists, but there is no matching listing record to compare."
                recommendation = "Load or match the product listing before assessing its content."
            st.markdown(f'<div class="decision-card {card_class}"><h4>{html.escape(headline)}</h4><p>{html.escape(interpretation)}</p><p class="recommendation"><b>Recommended manual check:</b> {html.escape(recommendation)}</p></div>', unsafe_allow_html=True)

            customer_side, listing_side = st.columns(2, gap="large")
            with customer_side:
                st.markdown("#### What customers say")
                st.caption(f"{len(matching_reviews):,} supporting low-rated reviews")
                render_review_cards(
                    matching_reviews, tags, selected_rule,
                    [selected_parent, selected_concern, rating_filter, year_filter,
                     verified_filter, product_type_filter], RAW_REVIEWS,
                )
            with listing_side:
                st.markdown("#### Product listing wording")
                if listing and selected_parent in assessments:
                    assessment = assessments[selected_parent]["concerns"][selected_concern]
                    matched_fields = {excerpt["field"] for excerpt in assessment["excerpts"]}
                    for field in ("features", "description", "details"):
                        content = listing_html(listing.get(field), selected_rule["terms"])
                        match_label = " · topic mentioned" if field in matched_fields else ""
                        with st.expander(f"{field.title()}{match_label}", expanded=field in matched_fields or (not matched_fields and field == "features")):
                            # Use statements: Streamlit magic displays inline conditional return values.
                            if not metadata["available"].get(field):
                                st.caption("Source field unavailable.")
                            elif content:
                                st.markdown(content, unsafe_allow_html=True)
                            else:
                                st.caption("Field is available but empty.")
                    with st.expander("Source and matching details"):
                        st.caption("Listing fields checked: " + (", ".join(field.title() for field in assessment["searched"]) or "None available"))
                        st.caption(f"Listing source: {metadata['source']}")
                        st.caption(f"Parent product ID: {selected_parent}")
                else:
                    st.info("No matching listing-information record.")
        else:
            review_rows = [row for row in evidence["reviews"] if row["rating"] <= 2]
            st.info("Choose a customer concern above to compare review evidence with the exact listing text.")
            st.markdown("#### Customer reviews")
            render_review_cards(
                review_rows, tags, None,
                [selected_parent, selected_concern, rating_filter, year_filter,
                 verified_filter, product_type_filter], RAW_REVIEWS,
            )

        if metadata and selected_parent in assessments:
            relevant = [selected_concern] if selected_concern else [item["id"] for item in CONCERNS]
            status_rows = []
            for concern_id in relevant:
                assessment = assessments[selected_parent]["concerns"][concern_id]
                status_rows.append({"Customer concern": concern_labels[concern_id], "Information to check": assessment["attribute"], "What the app found": friendly_status(assessment["status"])})
            with st.expander("How this assessment was calculated"):
                st.caption("The app looks for concern-related terms in features, description, and details. This is a screening check, not a quality judgment.")
                st.dataframe(pd.DataFrame(status_rows), hide_index=True, width="stretch")

        st.divider()
        st.markdown("#### What would you like to do next?")
        save_side, compare_side = st.columns(2)
        with save_side:
            render_save_button(
                selected_parent, metadata_lookup, selected_concern,
                {"rating": rating_filter, "year": year_filter,
                 "verified_purchase": verified_filter, "product_type": product_type_filter},
                on_open_queue=open_queue,
            )
        with compare_side:
            st.button("Compare this product", icon=":material/compare_arrows:", key="workflow_compare_product", width="stretch",
                      on_click=compare_product, args=(selected_parent, selected_concern, evidence["total"]))
            st.caption("Optional: bring this product into a comparison under the same filters.")

if active_view == "Compare Products":
    st.caption("Compare products under the same review filters. Return to evidence when you are ready to save a follow-up.")
    st.button("Back to evidence", icon=":material/arrow_back:", key="workflow_comparison_back", on_click=go_to_tab, args=("Product Review",))
    render_comparison(
        scope, tags, metadata_lookup,
        active_filters=[rating_filter, year_filter, verified_filter, product_type_filter],
        raw_path=RAW_REVIEWS,
    )

if active_view == "Investigation Queue":
    render_investigation_queue(
        scope, tags, ranking, metadata_lookup, set(reviews.parent_asin),
        on_resume=resume_investigation, on_review=lambda: go_to_tab("Product Review"),
    )


if active_view == "Safety Context":
    st.caption("Reference view · category context is separate from product-specific review evidence.")
    st.button("Back to evidence", icon=":material/arrow_back:", key="workflow_safety_back", on_click=go_to_tab, args=("Product Review",))
    st.subheader("Appliance safety context")
    st.markdown(f'<div class="source-box"><b>Important:</b> CPSC records are category-level context only. They are not matched to Parent ASINs and do not mean a dashboard product was recalled. <a href="{CPSC_DATA_URL}">Search official CPSC recalls</a>.</div>', unsafe_allow_html=True)
    if not cpsc_context:
        st.warning("Prepared CPSC context is unavailable. Run python -m scripts.prepare_external_context to retrieve it from the official API.")
    else:
        recall_rows = []
        for record in cpsc_context["records"]:
            recall_rows.append({
                "record": record,
                "date": pd.to_datetime(record.get("RecallDate"), errors="coerce"),
                "hazard_group": cpsc_hazard_group(record),
                "terms": record.get("context_terms", []),
            })
        term_options = ["All appliance searches", *cpsc_context["search_terms"]]
        hazard_options = sorted({row["hazard_group"] for row in recall_rows})
        safety_filter1, safety_filter2 = st.columns(2)
        term_filter = safety_filter1.selectbox("Appliance context", term_options, key="cpsc_term")
        hazard_filter = safety_filter2.selectbox("Hazard type", ["All hazards", *hazard_options], key="cpsc_hazard")
        filtered_recalls = [row for row in recall_rows if (term_filter == "All appliance searches" or term_filter in row["terms"]) and (hazard_filter == "All hazards" or row["hazard_group"] == hazard_filter)]

        s1, s2, s3 = st.columns(3)
        s1.metric("Context recalls", f"{len(filtered_recalls):,}")
        s2.metric("Coverage begins", cpsc_context["recall_date_start"])
        s3.metric("Retrieved", cpsc_context["retrieved_on"])
        hazard_counts = pd.Series([row["hazard_group"] for row in filtered_recalls]).value_counts()
        if not hazard_counts.empty:
            hazard_fig = go.Figure(go.Bar(x=hazard_counts.values, y=hazard_counts.index, orientation="h", marker_color=ORANGE))
            hazard_fig.update_layout(height=280, margin=dict(l=0, r=20, t=35, b=20), title="Recall context by hazard", yaxis=dict(autorange="reversed"), paper_bgcolor="white", plot_bgcolor="white", showlegend=False)
            st.plotly_chart(hazard_fig, width="stretch", config={"displayModeBar": False})
        if not filtered_recalls:
            st.info("No CPSC context records match these filters.")
        for index, row in enumerate(filtered_recalls[:20]):
            record = row["record"]
            product_names = ", ".join(item.get("Name", "") for item in record.get("Products", []) if item.get("Name"))
            hazard_text = " ".join(item.get("Name", "") for item in record.get("Hazards", []))
            remedies = ", ".join(item.get("Option", "") for item in record.get("RemedyOptions", []) if item.get("Option")) or "See recall notice"
            with st.expander(f"{row['date'].date() if not pd.isna(row['date']) else 'Date unavailable'} · {record.get('Title', 'Untitled recall')}", expanded=index == 0):
                st.write(f"**Product context:** {product_names or 'Not specified'}")
                st.write(f"**Hazard:** {hazard_text or 'See official notice'}")
                st.write(f"**Remedy:** {remedies}")
                st.link_button("Open official CPSC notice", record.get("URL") or CPSC_DATA_URL)
        if len(filtered_recalls) > 20:
            st.caption(f"Showing the first 20 of {len(filtered_recalls):,} matching context records.")

date_min = reviews.date.min().date()
date_max = reviews.date.max().date()
metadata_source = metadata["source"] if metadata else "Not supplied"
with st.expander("Reading notes & data sources"):
    st.caption('Video evidence: Some source reviews reference videos. Select “Video evidence · View details” '
           'beside a review’s date to check its evidence. Videos cannot be played in this dashboard because '
           'the dataset provides reference IDs without video files or playable links. '
           'The source does not confirm whether privacy restrictions caused their unavailability.')
    st.markdown(
        f'<p class="footer-note"><b>Sources:</b> <a href="{AMAZON_DATA_URL}">Amazon Reviews 2023</a> Appliances sample '
        f'({len(reviews):,} reviews; {date_min} to {date_max}); <a href="{CPSC_DATA_URL}">CPSC recalls</a> category-level safety context. '
        f'<b>Listing information:</b> {metadata_source}. '
        'Concern matches and missing-information signals are screening prompts for manual review, not proof of defects, recall status, historical listing omissions, or what a customer saw at purchase time.</p>',
        unsafe_allow_html=True,
    )
