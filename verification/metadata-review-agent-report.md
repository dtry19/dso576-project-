# Metadata and Review Data Auditor — run report

## Run and scope

- Reviewer: Zhangli Tong, using Codex to follow Dalin Try's `agents/metadata-review-auditor.md` instructions (all five PORTS sections).
- Date: December 3, 2026 (America/Los_Angeles).
- Source baseline: `e0b6acf3ad7bf5c808057a5d6b284ffab729317c`, fetched again before preparing this report. The only code changes in this verification branch are three test-helper imports; application behavior and datasets were not changed.
- Entry points: `new_dashboard.py` and `streamlit_app.py`; configured inputs are defined in `app/dashboard_data.py`.
- Live URL checked earlier on December 3: https://dso576-amazon-project.streamlit.app/ . The deployed commit was not exposed, so live observations are recorded separately from repository verification.

## Feedback 1: Python appearing in Exact Listing text

**Result: PASS in local regression checks; the two live cases inspected also displayed readable listing text.**

The focused UI test exercises both entry points, selects Compatibility, and checks Features, Description, and Details against the formatter output for a populated listing and an empty-description listing. It asserts that neither Python help panels nor code panels appear. Formatter tests also check separate feature bullets, nested labels, units, numeric zero, escaped source markup, and highlighting around HTML entities.

The raw, cleaned, and metadata files contain zero occurrences of `unsafe_allow_html`. Source history contains an inline conditional rendering expression that could emit a Streamlit object as an unintended help panel. This supports a rendering explanation rather than deleting review data to hide the symptom; this run did not recreate the historical deployed failure. The team's existing listing formatter and explicit rendering were already present before this audit.

Live reproduction: open **2 Check evidence**, choose a product, select Compatibility, and expand Product listing wording fields.

| Product | Observed on the live app |
| --- | --- |
| `B00GPXASXK` — #4 Cone Shape Permanent Coffee Filter | Five separate feature bullets, readable description, and details retaining dimensions and weight units; no Python code/help panel observed. |
| `B083Q6Y54F` — G.a HOMEFAVOR Cold Brew Coffee Infuser | Description explicitly said “Field is available but empty.” Details retained dimensions and weight; no Python code/help panel observed. |

These were point-in-time browser observations in the available session, not an uptime or anonymous-access guarantee. No screenshot artifact is included in this report.

## Feedback 2: expand to at least 10,000 reviews

**Result: PASS for the checked-in inputs and local application checks.**

The audit independently counted the files instead of relying on the dashboard label. `verification/reconcile_agent_inputs.py` uses standard-library JSON parsing, hashes, and join-cardinality calculations; the focused tests additionally exercise the actual application loader and join.

| Check | Observed |
| --- | ---: |
| Raw reviews, `dataset/Appliances_10000.jsonl` | 10,000 |
| Cleaned reviews, `output/Appliances_cleaned_10000.jsonl` | 10,000 |
| Original reviews preserved at the start of the expanded raw file | 1,000 |
| QA example subset | 50 |
| Exact duplicate raw / cleaned records (excluding cleaned row reference) | 0 / 0 |
| Distinct reviewed `parent_asin` values | 5,224 |
| Metadata records / duplicate metadata keys | 5,224 / 0 |
| Matched / unmatched reviewed products | 5,224 / 0 |
| Review rows after the left join | 10,000 |
| Low-rated reviews (1–2 stars) | 1,054 |
| Verified-purchase reviews | 8,959 |
| Metadata records without populated features, description, or details | 11 |

The original/raw/cleaned hashes match the provenance manifest. Cleaned row references cover raw rows 1–10,000 exactly once; the manifest has 10,000 distinct source locations. The documented expansion keeps the original sample and then takes unseen complete records in official source order. It is a convenience sample, not a random or representative sample. The upstream file was not downloaded again during this audit; provenance conclusions are bounded by the stored records and manifest.

The live overview also showed 10,000 reviews, 1,054 low-rated reviews, and 5,224 products. A matched metadata record does not mean every listing field is populated: the 11 empty-content records remain a limitation.

## Test-harness issue found and repaired

The agent's named-module command initially failed because UI tests imported `ui_helpers` as a top-level module. Discovery from the tests directory had previously hidden that assumption. This came from the earlier UI test update, not from Dalin's agent instructions.

Changed only the import to `from tests.ui_helpers import choose_product` in:

- `tests/test_dashboard_navigation.py`
- `tests/test_listing_ui.py`
- `tests/test_overview_usability.py`

The initial run reported six successful tests and one module-load error. A temporary `PYTHONPATH=tests:.` run confirmed the import diagnosis, but that workaround was not kept as the final solution. The package-qualified imports let the documented command run without a special environment setting.

Reproduce from the repository root:

```bash
.venv/bin/python -m unittest tests.test_expanded_data tests.test_listing_display tests.test_listing_ui -v
.venv/bin/python verification/reconcile_agent_inputs.py
```

Evidence files: `metadata-review-tests-initial.log`, `metadata-review-tests-workaround.log`, `metadata-review-tests-fixed.log`, and `metadata-review-counts.json`, all in this directory. The fresh fixed run completed **7 tests in 77.076 seconds, OK**. This is a focused seven-test command, not a claim about the full test suite.

## Suggestions and human review

The other two modified test modules were checked separately with `.venv/bin/python -m unittest tests.test_dashboard_navigation tests.test_overview_usability -v`: **5 tests in 102.683 seconds, OK**. This covered comparison reruns, navigation scope, saved checks, unavailable restored filters, and search recovery. Output is in `verification/ui-import-regression-tests.log`. Together these are 12 passing tests across the two commands; the full suite was not rerun for this import-only change.

This run adopted the agent's suggestion to verify stored inputs independently of the dashboard labels. It also retained the existing explicit missing-field messages. For the test failure, the temporary environment workaround was revised into a source-level package import fix so teammates can use the documented command directly. No application calculations or evidence records were changed to obtain a pass.

These describe this audit's implementation choices. Dalin's approval of merging this verification branch remains a separate team decision. The response letter should use the actual merged revision and should not claim that this audit introduced the team's earlier metadata repair or dataset expansion.
