"""Galaxy Singularity containers: a directory listing of the CVMFS ``all`` folder.

Only names, sizes and mtimes are read, never file contents. Column meanings and the
``is_release`` rule are in ``docs/schema.md`` (``container`` table and section 10).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from shelley_db.sources.base import (
    SourceError,
    SourceInfo,
    cvmfs_revision,
    sha256,
    utc_now,
)

SOURCE_NAME = "galaxy-containers"
DEFAULT_ROOT = Path("/cvmfs/singularity.galaxyproject.org/all")
HEADER = "entry\ttype\tsize_bytes\tmodified_at\n"

_DOTTED = re.compile(r"v?[0-9]+(\.[0-9]+)*")
_HEX_HASH = re.compile(r"[0-9a-f]{7,40}")
_PRERELEASE = re.compile(r"(?<![a-z])(dev|rc|alpha|beta|pre|snapshot)", re.IGNORECASE)
_MULLED_PREFIXES = ("mulled-v1-", "mulled-v2-")
_CONTROL = re.compile(r"[\t\r\n]")


@dataclass(frozen=True)
class Container:
    """One row of the ``container`` table."""

    file_name: str
    name: str
    tag: str | None
    version: str | None
    build: str | None
    is_release: int | None
    kind: str
    size_bytes: int | None
    modified_at: str | None


@dataclass(frozen=True)
class ContainersSnapshot:
    info: SourceInfo
    containers: list[Container]
    source_copy: bytes


def _is_release(version: str) -> int | None:
    if _DOTTED.fullmatch(version):
        return 1
    if version == "latest" or _PRERELEASE.search(version):
        return 0
    if _HEX_HASH.fullmatch(version) and re.search("[a-f]", version):
        return 0
    return None


def _split(file_name: str, size: int | None, mtime: str | None) -> Container:
    name, sep, tag = file_name.partition(":")
    if not sep or not tag:
        return Container(
            file_name, file_name, None, None, None, None, "other", size, mtime
        )
    version, dashes, build = tag.partition("--")
    kind = "mulled" if name.startswith(_MULLED_PREFIXES) else "package"
    release = _is_release(version) if kind == "package" else None
    return Container(
        file_name,
        name,
        tag,
        version,
        build if dashes else None,
        release,
        kind,
        size,
        mtime,
    )


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(int(timestamp), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def read(root: Path = DEFAULT_ROOT) -> ContainersSnapshot:
    """List ``root`` once and return the container rows plus the committed source copy."""
    entries: list[tuple[str, bool, int, float]] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                if entry.name.startswith("."):
                    continue
                try:
                    st = entry.stat()
                    is_dir = entry.is_dir()
                except OSError:
                    st = entry.stat(follow_symlinks=False)
                    is_dir = False
                entries.append((entry.name, is_dir, st.st_size, st.st_mtime))
    except OSError as exc:
        raise SourceError(f"{SOURCE_NAME}: cannot read folder {root}: {exc}") from exc
    if not entries:
        raise SourceError(f"{SOURCE_NAME}: expected entries in {root}, found none")
    entries.sort(key=lambda e: e[0])

    containers: list[Container] = []
    lines = [HEADER]
    for file_name, is_dir, size, mtime in entries:
        stamp = _iso(mtime)
        size_value = None if is_dir else size
        containers.append(_split(file_name, size_value, stamp))
        lines.append(
            f"{_CONTROL.sub(' ', file_name)}\t{'d' if is_dir else 'f'}\t"
            f"{'' if size_value is None else size_value}\t{stamp}\n"
        )
    try:
        source_copy = "".join(lines).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise SourceError(
            f"{SOURCE_NAME}: an entry name in {root} is not valid UTF-8"
        ) from exc
    info = SourceInfo(
        name=SOURCE_NAME,
        title="Galaxy BioContainers (Singularity) on CVMFS",
        path=str(root),
        version=cvmfs_revision(root),
        hash=sha256(source_copy),
        bytes=len(source_copy),
        license_name=None,
        license_path=None,
        read_at=utc_now(),
        attribution=(
            "Galaxy Project BioContainers Singularity images (singularity.galaxyproject.org), via CVMFS; no licence stated"
        ),
        record_count=len(containers),
        record_unit="entries",
    )
    return ContainersSnapshot(info=info, containers=containers, source_copy=source_copy)
