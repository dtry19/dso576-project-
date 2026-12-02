# Metadata handling fixes

The dashboard still uses the bundled 10,000-review sample and its original
5,224 matching listing records. Source JSONL files and their capture metadata
have not been rewritten. Missing descriptions and features are not inferred.

- The category filter says **Source category** when mapped to Amazon's broad
  `main_category`. It retains **Product type** for uploads mapped to a real type.
- Category whitespace is normalized consistently for selectors and filtering.
- Records with no features, description, or details require manual review.
  Their gap count is unavailable and they cannot generate a metadata-gap priority.
  Partially populated records remain searchable, with missing fields disclosed.
- Source record matching and populated-field coverage are explained separately.
- Invalid default files and missing mapping sidecars produce actionable errors
  while review-only functionality remains available.
- Mapping fields must match the six documented normalized fields. Capture dates
  must be valid ISO calendar dates or null when unknown.
- Future metadata extraction preserves the existing files if any reviewed parent
  is missing, and records the actual UTC capture date on successful extraction.
- Supporting-review tables retain numeric counts and nullable unavailable values.

The same analysis fixes are applied to the separate Amazon UI review preview.
The original working dashboard and the Desktop UI review are unchanged.

Validation: `python -m unittest discover -s tests -v`.
