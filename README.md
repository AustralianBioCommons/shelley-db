# shelley-db

Builds one SQLite catalogue of bioinformatics tools (RSEc, Galaxy containers and
reference data, EESSI). It is used by [shelley](https://github.com/Sydney-Informatics-Hub/shelley).

This repository is under construction. `shelley-db build` reads the four sources and
writes `build/shelley.db` plus the text exports under `data/`. Embeddings and the
quality gate are not built yet.

## Development

```bash
uv sync --extra dev        # add --extra embeddings for the embedding tests
uv run pytest -q
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
