"""What every source module shares: its provenance row and its one error type."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


class SourceError(Exception):
    """A source is unreachable, empty or has changed shape.

    Raised instead of returning partial data. The message names the source and says
    what was expected and what was found.
    """


@dataclass(frozen=True)
class SourceInfo:
    """One row of the ``source`` table. Column meanings are in ``docs/schema.md``."""

    name: str
    title: str
    path: str
    version: str
    hash: str
    bytes: int
    license_name: str | None
    license_path: str | None
    read_at: str
    attribution: str | None
    record_count: int
    record_unit: str


def sha256(data: bytes) -> str:
    """The ``source.hash`` value for ``data``: ``sha256:<hex>``."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def utc_now() -> str:
    """The current time as ISO 8601 UTC to the second, for ``source.read_at``."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def cvmfs_revision(path: Path) -> str:
    """The CVMFS repository revision of ``path``, or ``unknown`` when it can't be read."""
    try:
        return os.getxattr(path, "user.revision").decode().strip() or "unknown"
    except (OSError, AttributeError):
        return "unknown"
