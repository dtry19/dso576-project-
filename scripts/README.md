# Data preparation and build commands

Run commands from the repository root after `uv sync --frozen`.

| Task | Command |
| --- | --- |
| Expand the source review sample (network required) | `uv run python -m scripts.expand_reviews` |
| Prepare matching listing metadata (network required) | `uv run python -m scripts.prepare_metadata` |
| Run the original cleaning notebook | `uv run python -m scripts.prepare_reviews` |
| Build the offline HTML dashboard | `uv run python -m scripts.build_dashboard` |
| Verify the offline dashboard in Chrome | `uv run python -m scripts.verify_browser` |

The HTML builder reads `app/templates/dashboard_template.html` and writes `output/dashboard.html`. Use `--output /path/preview.html` to select another destination. It accepts optional `--metadata /path/listings.jsonl` with an adjacent mapping file.

Preparation commands generate data; they are not required to run the dashboard when the bundled inputs are already present. The notebook runner executes `notebooks/Jamie Data Cleaning.ipynb` with the repository root as its working directory and verifies that the notebook and raw source are unchanged.

[Back to the project README](../README.md)
