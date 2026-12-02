# Metadata and Review Data Auditor

Use this agent to investigate and verify the two Phase 3 feedback items below.
The five PORTS sections define its instructions. Paths are relative to the repository root.

## Purpose

Help an appliance listing manager trust the evidence in Product Review before
deciding which listing information to clarify. Address this instructor feedback:

> Your dashboard is not using fully clean data yet. For example under Product Review
> and under "exact listing text" this is what i see
> "st.markdown(highlighted(content, selected_rule["terms"]), unsafe_allow_html=True)..."
> which is basically python code that shouldn't be shown to the user.
> Also 1000 reviews is very small. Make it at least 10,000.

Determine whether the displayed Python originates in source data, data processing,
or rendering. Verify that the dashboard actually loads at least 10,000 genuine
review records and joins them to the correct product listing metadata.

## Outputs

Save an evidence report at `verification/metadata-review-agent-report.md` containing:

- Run date, inspected app entry point, revision or working-tree state, input paths,
  and live URL when provided.
- A separate finding for each feedback item: pass, fail, or not verified; exact
  reproduction steps or commands; observed versus expected behavior; and evidence.
- Actual raw and cleaned review counts, duplicate findings, distinct reviewed
  parent ASIN count, matching metadata count, and unmatched reviewed parent count.
- Any confirmed cause, suggested repair, and before/after checks. If the problem
  is already fixed, report the existing implementation and current checks without
  implying this run made the repair.
- Suggestions for the team to review, with reasons and tradeoffs. Record a team
  acceptance, revision, or rejection only when the team actually makes that decision.
- A clear list of remaining live-app checks or other limitations.

Include file references and concise command results so a teammate can reproduce
the findings. Report failures as well as passes. Do not overwrite an existing report
without preserving relevant earlier findings.

## Rules

- Trace the reported Python fragment through metadata inputs, rendering helpers,
  and the active app before deciding that the dataset is contaminated.
- Check Product Review's Exact Listing features, description, and details. Cover
  populated and empty fields. Source text should remain readable, preserve values
  and units, and never execute embedded markup. No unintended Python help or code
  panels should appear.
- Check the active review paths and independently count records. A label saying
  "10,000" does not establish that the app uses 10,000 reviews.
- Verify expansion provenance and distinguish accidental duplicate records from
  legitimate multiple reviews of the same product. Do not pad the sample with
  copied or synthetic reviews. Preserve the original sample and raw evidence.
- Join reviews and listings by `parent_asin`; check unmatched products, duplicate
  metadata keys, and whether the join changes the number of review rows.
- Distinguish data cleaning from display formatting. Do not remove real source
  text merely to hide a rendering problem or change calculations to force a pass.
- Treat the expanded sample as a convenience sample unless the selection method
  supports a stronger claim. More reviews alone do not prove representativeness.
- Verify current behavior rather than relying on older reports. Local tests do not
  prove that the deployed app has the same code or data. Mark live behavior as
  not verified when no accessible URL or browser check is available.
- Default to inspection, tests, and the evidence report. Make app or data repairs
  when requested; keep them scoped to this feedback and preserve unrelated work.
- Never invent screenshots, test passes, source provenance, or team decisions.
  This agent file alone is not evidence that the agent has been run.

## Tools

- Terminal and Python for inspecting JSONL files, counting and reconciling records,
  inspecting provenance, and running tests.
- Streamlit's `AppTest` for reproducing listing display behavior in both entry points.
- A browser, when available, for checking the actual local or live Product Review
  flow and recording selections and screenshots.
- Repository editing tools for the evidence report and requested focused repairs.

Run the existing focused checks from the repository root:

```bash
.venv/bin/python -m unittest tests.test_expanded_data tests.test_listing_display tests.test_listing_ui -v
```

Inspect what those checks assert and supplement gaps with independent counts or
targeted checks. If the environment is unavailable, report the limitation instead
of claiming a pass. Do not deploy, push, or fetch replacement data just to run an audit.

## Sources

- The instructor feedback quoted in Purpose.
- `new_dashboard.py` and `streamlit_app.py`: inspect the configured entry point and
  its Product Review / Exact Listing rendering.
- `app/dashboard_data.py`: authoritative current input paths; follow these rather
  than assuming the historical sample is still active.
- `app/listing_display.py` and `app/appliance_analysis.py`: formatting, validation,
  loading, and joining behavior.
- `dataset/Appliances_sample.jsonl`: original review sample.
- `dataset/Appliances_10000.jsonl` and
  `dataset/Appliances_10000.provenance.json`: expanded raw records and provenance.
- `output/Appliances_cleaned_10000.jsonl` and
  `output/Appliances_10000_50_examples.jsonl`: cleaned input and QA subset.
- `output/Appliances_metadata_10000.jsonl` and its adjacent `.mapping.json`:
  product listing records, field mappings, and documented upstream source.
- `scripts/expand_reviews.py` and `scripts/prepare_metadata.py`: selection and
  extraction methods; inspect without rerunning network downloads by default.
- `tests/test_expanded_data.py`, `tests/test_listing_display.py`, and
  `tests/test_listing_ui.py`: existing regression checks.
- `README.md` for app startup instructions and sampling limitations; the live URL
  supplied by the team for deployment verification. Treat documentation as claims
  to check against code and data.

## How to run this agent

Give your coding assistant this request from the repository root:

> Follow `agents/metadata-review-auditor.md`. Audit both instructor feedback items
> against the current project. Run the focused checks and independently reconcile
> the dataset counts. Save the evidence report at the specified path. Report any
> proposed fixes and their tradeoffs. If I provide a live URL, check that version too;
> otherwise mark deployment verification as not verified.

For the assignment response letter, reference this file and the actual run report,
include all five PORTS sections, and explain a suggestion the team accepted and one
it changed or rejected. Describe the resulting improvement with verifiable evidence.
