# Source and cleaning notebooks

- [Jamie Data Cleaning.ipynb](<Jamie Data Cleaning.ipynb>): original 1,000-review cleaning workflow.
- [proj_data.ipynb](proj_data.ipynb): earlier source exploration.

The notebooks were moved without changing their contents. Their relative data paths expect the **repository root** as the working directory, reading from `dataset/` and writing to `output/`.

To execute the cleaning notebook with that working directory:

```sh
uv run python -m scripts.prepare_reviews
```

[Back to the project README](../README.md)
