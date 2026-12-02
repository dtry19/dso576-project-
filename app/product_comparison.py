"""Interactive product comparison for the review dashboard."""
import html

import plotly.graph_objects as go
import streamlit as st

from app.appliance_analysis import CONCERNS
from app.review_cards import review_content, review_excerpt, review_markup, sort_reviews
from app.review_cards_ui import original_review_texts, open_review_reader, open_video_evidence

COMPARISON_STATE_KEYS = (
    "comparison_products", "comparison_primary", "comparison_secondary",
    "comparison_tertiary", "comparison_add_third", "comparison_minimum",
    "comparison_concern_mode", "comparison_evidence_concern",
    "comparison_review_order", "comparison_low_only",
)

COLORS = ["#232F3E", "#007185", "#FF9900"]


def render_comparison(scope, tags, metadata_lookup, *, active_filters, raw_path):
    def name(parent):
        title = str(metadata_lookup.get(parent, {}).get("product_title") or "").replace("174;", "®").strip()
        return title or f"Name unavailable · {parent}"

    def short_name(parent):
        title = name(parent)
        return title if len(title) <= 85 else title[:82] + "…"

    def concern_count(group, concern):
        return sum(any(tag["id"] == concern for tag in tags[int(i)])
                   for i in group.original_row_number)

    with st.container(border=True):
        st.subheader("Compare customer feedback")
        st.write("Choose two products to see how their ratings and customer concerns compare.")
        st.markdown("#### 1. Choose your products")
        with st.expander("More options"):
            minimum = st.selectbox("Minimum reviews per product", [1, 2, 3, 5],
                                   key="comparison_minimum",
                                   help="Only include products with this many reviews under the review filters.")
            st.caption("All comparisons use the current review filters. Products may be different types.")
        volumes = scope.parent_asin.value_counts()
        options = volumes[volumes.ge(minimum)].index.tolist()
        if len(options) < 2:
            st.session_state["comparison_products"] = []
            st.info("At least two products are needed. Lower the minimum reviews in More options or broaden the review filters.")
            return

        previous = st.session_state.get("comparison_products", [])
        if st.session_state.get("comparison_primary") not in options:
            st.session_state["comparison_primary"] = next((p for p in previous if p in options), options[0])
        first, second = st.columns(2)
        with first:
            product_a = st.selectbox("First product", options, format_func=name,
                                     key="comparison_primary", help="Type a product name to search the list.")
        remaining = [p for p in options if p != product_a]
        if st.session_state.get("comparison_secondary") not in remaining:
            first_type = metadata_lookup.get(product_a, {}).get("product_type")
            similar = [p for p in remaining if first_type and metadata_lookup.get(p, {}).get("product_type") == first_type]
            st.session_state["comparison_secondary"] = next((p for p in previous if p in remaining), (similar or remaining)[0])
        with second:
            product_b = st.selectbox("Compare with", remaining, format_func=name,
                                     key="comparison_secondary", help="Type a product name to search the list.")
        selected = [product_a, product_b]
        add_third = st.checkbox("Add a third product", key="comparison_add_third", disabled=len(options) < 3)
        if add_third and len(options) >= 3:
            third_options = [p for p in options if p not in selected]
            if st.session_state.get("comparison_tertiary") not in third_options:
                st.session_state["comparison_tertiary"] = third_options[0]
            selected.append(st.selectbox("Third product", third_options, format_func=name, key="comparison_tertiary"))
        st.session_state["comparison_products"] = selected
        st.caption("Current view: " + " · ".join(active_filters))
        product_types = {metadata_lookup.get(p, {}).get("product_type") for p in selected} - {None, ""}
        if len(product_types) > 1:
            st.caption("These products have different product types. Use the Product category filter to narrow the comparison.")
        groups = {p: scope[scope.parent_asin.eq(p)] for p in selected}

        st.markdown("#### 2. Compare the numbers")
        headers = []
        for index, (parent, color) in enumerate(zip(selected, COLORS), 1):
            headers.append(
                f'<th style="padding:16px 12px;text-align:left;vertical-align:top;width:{70/len(selected)}%;border-top:4px solid {color}">'
                f'<div style="color:{color};font-size:12px;margin-bottom:7px">PRODUCT {index}</div>'
                f'<div title="{html.escape(name(parent), quote=True)}" style="font-size:14px;line-height:1.5;font-weight:650">{html.escape(short_name(parent))}</div></th>'
            )
        measures = [
            ("Average rating", "Out of 5 stars", lambda g: f"{g.rating.mean():.2f} ★"),
            ("Low-rated reviews", "1–2 stars · lower share is fewer low ratings", lambda g: f"{g.rating.le(2).mean():.1%}<br><span style='font-size:12px;color:#687386;font-weight:400'>{int(g.rating.le(2).sum())} of {len(g)} reviews</span>"),
            ("Reviews compared", "Under the current filters", lambda g: f"{len(g):,}"),
            ("Verified purchases", "Share of compared reviews", lambda g: f"{g.verified_purchase.mean():.0%}"),
        ]
        rows = []
        for label, hint, calculate in measures:
            cells = "".join(f'<td style="padding:16px 12px;vertical-align:middle;font-size:20px;font-weight:650;border-top:1px solid #e2e7ec">{calculate(groups[p])}</td>' for p in selected)
            rows.append(f'<tr><td style="padding:16px 12px;border-top:1px solid #e2e7ec"><strong>{label}</strong><div style="font-size:12px;color:#687386;margin-top:4px">{hint}</div></td>{cells}</tr>')
        st.markdown('<div style="overflow-x:auto;border:1px solid #e2e7ec;border-radius:10px;background:white;color:#172235"><table style="border-collapse:collapse;width:100%;min-width:440px;table-layout:fixed"><thead><tr><th style="width:30%"></th>' + "".join(headers) + '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>', unsafe_allow_html=True)
        small = [f"Product {index}" for index, parent in enumerate(selected, 1) if len(groups[parent]) < 10]
        if small:
            st.caption("Small sample: " + " and ".join(small) + " have fewer than 10 reviews. Use the results as a starting point for investigation.")

        st.markdown("#### 3. Explore the evidence")
        st.caption("Choose a tab to explore concerns, read reviews, or see the full rating breakdown.")
        concerns, evidence, distribution = st.tabs(["Customer concerns", "Customer reviews", "Rating breakdown"])
        with distribution:
            st.markdown("#### How ratings are distributed")
            fig = go.Figure()
            for index, (parent, color) in enumerate(zip(selected, COLORS), 1):
                group = groups[parent]
                counts = [int(group.rating.eq(rating).sum()) for rating in range(1, 6)]
                fig.add_bar(name=f"Product {index}", x=[f"{n}★" for n in range(1, 6)],
                            y=[count / len(group) * 100 for count in counts],
                            customdata=counts, marker_color=color,
                            hovertemplate="%{x}: %{customdata} reviews (%{y:.1f}%)<extra>%{fullData.name}</extra>")
            fig.update_layout(barmode="group", height=280, yaxis_title="Share of compared reviews (%)",
                              yaxis=dict(range=[0, 100]), margin=dict(l=0, r=5, t=10, b=0),
                              legend=dict(orientation="h", y=-.2))
            st.plotly_chart(fig, width="stretch", key="comparison_ratings", config={"displayModeBar": False})

        with concerns:
            st.markdown("#### Which issues do customers mention?")
            st.caption("Only 1–2-star reviews are counted. A review can mention several concerns. Hover over a bar for the count and denominator.")
            mode = st.radio("Compare concerns by", ["Percentage", "Review count"], horizontal=True,
                            key="comparison_concern_mode")
            fig = go.Figure()
            no_low = []
            for index, (parent, color) in enumerate(zip(selected, COLORS), 1):
                low = groups[parent][groups[parent].rating.le(2)]
                if low.empty:
                    no_low.append(short_name(parent))
                    continue
                counts = [concern_count(low, rule["id"]) for rule in CONCERNS]
                values = [count / len(low) * 100 for count in counts] if mode == "Percentage" else counts
                fig.add_bar(name=f"Product {index}", y=[rule["label"] for rule in CONCERNS],
                            x=values, orientation="h", marker_color=color,
                            customdata=[[count, len(low)] for count in counts],
                            hovertemplate="%{y}: %{customdata[0]} of %{customdata[1]} low-rated reviews<extra>%{fullData.name}</extra>")
            if no_low:
                st.info("No low-rated reviews under these filters for: " + "; ".join(no_low) + ". Concern percentages are unavailable for these products.")
            if fig.data:
                largest = max(value for trace in fig.data for value in trace.x)
                if largest == 0:
                    st.info("No concern keywords matched the selected products' low-rated reviews. Open Customer reviews to read their feedback.")
                fig.update_layout(barmode="group", height=420, yaxis=dict(autorange="reversed"),
                                  xaxis=dict(range=[0, 100 if mode == "Percentage" else max(1, largest)],
                                             rangemode="tozero"),
                                  xaxis_title="Share of low-rated reviews (%)" if mode == "Percentage" else "Low-rated review count",
                                  margin=dict(l=0, r=10, t=10, b=0), legend=dict(orientation="h", y=-.2))
                st.plotly_chart(fig, width="stretch", key="comparison_concerns", config={"displayModeBar": False})

        with evidence:
            filter_col, order_col = st.columns(2)
            with filter_col:
                concern = st.selectbox("Focus on a concern", ["all"] + [r["id"] for r in CONCERNS],
                                       format_func=lambda value: "All concerns" if value == "all" else next(r["label"] for r in CONCERNS if r["id"] == value),
                                       key="comparison_evidence_concern")
            with order_col:
                order = st.selectbox("Review order", ["Lowest rating", "Most helpful", "Most recent"],
                                     key="comparison_review_order")
            if "comparison_low_only" not in st.session_state:
                st.session_state["comparison_low_only"] = True
            low_only = st.checkbox("Show only 1–2-star reviews", key="comparison_low_only")
            for panel, parent, color in zip(st.columns(len(selected)), selected, COLORS):
                with panel:
                    st.markdown(f"**{html.escape(short_name(parent))}**")
                    matches = groups[parent]
                    if low_only:
                        matches = matches[matches.rating.le(2)]
                    if concern != "all":
                        matches = matches[matches.original_row_number.map(lambda i: any(t["id"] == concern for t in tags[int(i)]))]
                    st.caption(f"{len(matches)} matching reviews · showing up to 5")
                    if matches.empty:
                        st.info("No reviews match. Try another concern or include all ratings.")
                    pattern = next((r["pattern"] for r in CONCERNS if r["id"] == concern), None)
                    ordered = sort_reviews(matches.to_dict("records"), "Newest" if order == "Most recent" else order)
                    originals = original_review_texts(str(raw_path), raw_path.stat().st_mtime_ns)
                    for review in ordered[:5]:
                        review_id = int(review["original_row_number"])
                        raw_text = originals.get(review_id, review["text"])
                        with st.container(border=True):
                            st.markdown(f"**{int(review['rating'])}★ · {html.escape(review['title'] or 'Untitled review')}**")
                            verified = "Verified purchase" if review["verified_purchase"] else "Not verified"
                            st.caption(f"{review['date']:%b %d, %Y} · {verified} · {int(review['helpful_vote']):,} helpful votes")
                            excerpt = review_excerpt(raw_text, pattern)
                            st.markdown(f'<p class="review-card-excerpt">{review_markup(excerpt, pattern)}</p>', unsafe_allow_html=True)
                            if st.button("Read full review", key=f"comparison_read_{parent}_{review_id}", width="stretch"):
                                open_review_reader(review, raw_text, pattern)
                            _, references = review_content(raw_text)
                            videos = [r for r in references if r["kind"] == "VIDEOID"]
                            if videos and st.button("Video evidence · View details", key=f"comparison_video_{parent}_{review_id}", width="stretch"):
                                open_video_evidence(review, videos)

        st.caption("Product names: prepared listing metadata, Amazon Reviews 2023, McAuley Lab. Comparisons describe this review sample; products may be different types.")
