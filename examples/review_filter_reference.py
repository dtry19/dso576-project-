"""Kristine's filtering reference; not imported or run by the dashboard."""
# Filter summary and statistics contributed by Kristine Shi

def filtered_reviews(reviews, rating, year, verified, product_type, metadata):
    scope = reviews.copy()

    # Filter 1: Rating
    if rating == "1–2 stars":
        scope = scope.loc[scope.rating.le(2)]
    elif rating != "All ratings":
        scope = scope.loc[scope.rating.eq(int(rating[0]))]

    # Filter 2: Review year
    if year != "All years":
        scope = scope.loc[scope.date.dt.year.eq(int(year))]

    # Filter 3: Verified purchase
    if verified == "Verified only":
        scope = scope.loc[scope.verified_purchase]
    elif verified == "Not verified":
        scope = scope.loc[~scope.verified_purchase]

    # Filter 4: Product type
    if metadata and product_type != "All product types":
        lookup = {
            row["parent_asin"]:
            row.get("product_type") or "Unknown / unavailable"
            for row in metadata["records"]
        }
        labels = scope.parent_asin.map(
            lambda parent: lookup.get(parent, "Unknown / unavailable")
        )
        scope = scope.loc[labels.eq(product_type)]

    return scope.copy()

def summarize_filters(reviews, scope, rating, year,
                      verified, product_type):
    total = len(reviews)
    matched = len(scope)

    return {
        "total_reviews": total,
        "matching_reviews": matched,
        "excluded_reviews": total - matched,
        "matching_products": scope.parent_asin.nunique(),
        "retention_rate": round(
            matched / total * 100, 2
        ) if total > 0 else 0,
        "active_filters": {
            "Rating": rating,
            "Review Year": year,
            "Verified Purchase": verified,
            "Product Type": product_type
        }
    }
