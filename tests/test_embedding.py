"""Tests for shelley_db.embedding (vector computation)."""

import struct
import sys
import types
from typing import Any

import pytest

from shelley_db import embedding as sh_embedding


def test_compute_embeddings_preserves_order_and_normalises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("numpy")

    class FakeTextEmbedding:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def embed(self, texts: list[str], batch_size: int = 16) -> list[list[float]]:
            assert batch_size == 16
            return [[float(len(t)), 1.0, 0.0, 0.0] for t in texts]

    monkeypatch.setitem(
        sys.modules,
        "fastembed",
        types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
    )

    blobs = sh_embedding.compute_embeddings(["x" * 100, "y" * 20, "z"])

    assert len(blobs) == 3
    vals = [struct.unpack("<4e", b) for b in blobs]
    # Longer text -> larger first component before normalising -> smaller second after.
    assert vals[0][1] < vals[1][1] < vals[2][1]
    norms = [sum(x * x for x in v) ** 0.5 for v in vals]
    assert norms == pytest.approx([1.0, 1.0, 1.0], abs=1e-3)
