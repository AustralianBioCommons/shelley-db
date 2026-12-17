# shelley-db

Builds one SQLite catalogue of bioinformatics tools (RSEc, Galaxy containers and
reference data, EESSI). It is used by [shelley](https://github.com/Sydney-Informatics-Hub/shelley).

This repository is under construction. Only the builder scripts for RSEc metadata, the
Galaxy container cache and the search index exist so far.

## Development

```bash
uv sync --extra dev        # add --extra embeddings for the embedding tests
uv run pytest -q
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
