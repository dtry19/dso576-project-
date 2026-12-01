"""Comparison scope, denominators, selection state, and shared reader integration."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from streamlit.testing.v1 import AppTest


class ProductComparisonTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        path = Path(self.folder.name) / "reviews.jsonl"
        rows = []
        for index, (parent, rating, verified) in enumerate(
            [("A", 1, True), ("A", 2, False), ("A", 5, True),
             ("B", 5, True), ("B", 4, True), ("C", 1, False)], 1
        ):
            rows.append(dict(parent_asin=parent, asin=parent, rating=rating,
                             verified_purchase=verified, helpful_vote=index,
                             original_row_number=index, timestamp=f"2020-01-0{index}T00:00:00Z",
                             title=f"Review {index}", text=f"Original review wording {index}."))
        path.write_text("\n".join(json.dumps(row) for row in rows))
        self.app = AppTest.from_string(f'''
import json
from pathlib import Path
import pandas as pd
import streamlit as st
from app.product_comparison import COMPARISON_STATE_KEYS, render_comparison
raw = Path({str(path)!r})
scope = pd.DataFrame(json.loads(line) for line in raw.read_text().splitlines())
scope["date"] = pd.to_datetime(scope.timestamp, utc=True)
def reset():
    for key in COMPARISON_STATE_KEYS:
        st.session_state.pop(key, None)
st.button("Reset comparison", on_click=reset)
if st.checkbox("Only five stars", key="test_five"):
    scope = scope[scope.rating.eq(5)]
if st.checkbox("Only product A", key="test_single"):
    scope = scope[scope.parent_asin.eq("A")]
tags = {{1: [{{"id": "noise"}}], 2: [{{"id": "noise"}}, {{"id": "installation"}}],
        3: [], 4: [], 5: [], 6: [{{"id": "installation"}}]}}
metadata = {{p: {{"product_title": title, "product_type": "Appliances"}}
            for p, title in (("A", "Coffee Filter <A>"), ("B", "Coffee Filter B"), ("C", "Coffee Filter C"))}}
render_comparison(scope, tags, metadata, active_filters=["Test scope"], raw_path=raw)
''', default_timeout=20).run()
        self.assertHealthy()

    def assertHealthy(self):
        self.assertFalse(self.app.exception, [e.message for e in self.app.exception])
        self.assertFalse(self.app.error)

    def test_metrics_and_concern_denominators(self):
        table = next(m.value for m in self.app.markdown if "<table" in m.value)
        self.assertIn("Coffee Filter &lt;A&gt;", table)
        self.assertIn("2.67 ★", table)
        self.assertIn("66.7%", table)
        self.assertIn("2 of 3 reviews", table)
        charts = {chart.key: json.loads(chart.proto.spec) for chart in self.app.get("plotly_chart")}
        data = charts["comparison_concerns"]["data"]
        self.assertEqual(len(data), 1)  # B has no low-rated reviews: no false zero denominator.
        noise = data[0]["y"].index("Noise")
        self.assertEqual(data[0]["x"][noise], 100)
        self.assertEqual(data[0]["customdata"][noise], [2, 2])
        self.app.radio(key="comparison_concern_mode").set_value("Review count").run()
        self.assertHealthy()
        chart = next(c for c in self.app.get("plotly_chart") if c.key == "comparison_concerns")
        self.assertEqual(json.loads(chart.proto.spec)["data"][0]["x"][noise], 2)

    def test_three_products_switching_and_reset(self):
        self.app.checkbox(key="comparison_add_third").check().run()
        self.assertHealthy()
        self.assertEqual(len(set(self.app.session_state["comparison_products"])), 3)
        self.app.selectbox(key="comparison_primary").set_value("B").run()
        self.assertHealthy()
        self.assertEqual(len(set(self.app.session_state["comparison_products"])), 3)
        self.app.button[0].click().run()
        self.assertHealthy()
        self.assertEqual(len(self.app.session_state["comparison_products"]), 2)
        self.assertFalse(self.app.checkbox(key="comparison_add_third").value)

    def test_global_filters_insufficient_products_and_recovery(self):
        self.app.checkbox(key="test_five").check().run()
        self.assertHealthy()
        self.assertTrue(any("No low-rated reviews" in m.value for m in self.app.info))
        self.app.checkbox(key="test_single").check().run()
        self.assertHealthy()
        self.assertTrue(any("At least two products" in m.value for m in self.app.info))
        self.app.checkbox(key="test_single").uncheck().run()
        self.app.checkbox(key="test_five").uncheck().run()
        self.app.selectbox(key="comparison_minimum").set_value(5).run()
        self.assertHealthy()
        self.assertEqual(self.app.session_state["comparison_products"], [])
        self.app.selectbox(key="comparison_minimum").set_value(1).run()
        self.assertHealthy()
        self.assertEqual(len(self.app.session_state["comparison_products"]), 2)

    def test_shared_full_review_reader_and_empty_evidence(self):
        self.app.button(key="comparison_read_A_1").click().run()
        self.assertHealthy()
        self.assertTrue(any("Original review wording 1." in m.value for m in self.app.markdown))
        self.app.button(key="close_review_reader").click().run()
        self.app.selectbox(key="comparison_evidence_concern").set_value("durability").run()
        self.assertHealthy()
        self.assertTrue(any("No reviews match" in m.value for m in self.app.info))


if __name__ == "__main__":
    unittest.main()
