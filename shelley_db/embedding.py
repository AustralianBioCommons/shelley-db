"""Optional embedding support (``shelley-db[embeddings]``).

``numpy`` and ``fastembed`` are imported lazily, so the rest of the package needs
only the standard library. The model cache location is fastembed's default and can
be set with the FASTEMBED_CACHE_PATH environment variable.
"""

from __future__ import annotations

import importlib.util
import logging

log = logging.getLogger(__name__)

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
EMBEDDING_DIM = 384

_BATCH_SIZE = 16
_LOG_EVERY = 500


def embeddings_available() -> bool:
    """Return True if optional ``numpy`` and ``fastembed`` packages are installed."""
    return (
        importlib.util.find_spec("numpy") is not None
        and importlib.util.find_spec("fastembed") is not None
    )


def compute_embeddings(texts: list[str]) -> list[bytes]:
    """Compute L2-normalised float16[384] embedding blobs via fastembed.

    The result is in the same order as ``texts``.
    """
    import numpy as np  # noqa: PLC0415
    from fastembed import TextEmbedding  # noqa: PLC0415

    model = TextEmbedding(EMBEDDING_MODEL)
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    sorted_texts = [texts[i] for i in order]

    blobs: list[bytes] = [b""] * len(texts)
    for done, (orig_idx, vec) in enumerate(
        zip(order, model.embed(sorted_texts, batch_size=_BATCH_SIZE), strict=True),
        start=1,
    ):
        arr = np.asarray(vec, dtype=np.float32)
        norm = float(np.linalg.norm(arr))
        if norm > 0.0:
            arr = arr / norm
        blobs[orig_idx] = arr.astype(np.float16).tobytes()
        if done % _LOG_EVERY == 0:
            log.info("Embedded %d/%d texts", done, len(texts))
    return blobs
