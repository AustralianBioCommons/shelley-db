"""Tests for the Galaxy containers source: split rules, TSV copy and errors."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from shelley_db.sources import base as sh_base
from shelley_db.sources import containers as sh_containers


def make_root(
    tmp_path: Path, files: dict[str, int] | None = None, dirs: tuple[str, ...] = ()
) -> Path:
    root = tmp_path / "all"
    root.mkdir()
    for name, size in (files or {}).items():
        (root / name).write_bytes(b"x" * size)
    for name in dirs:
        (root / name).mkdir()
    return root


@pytest.fixture
def snapshot(tmp_path: Path) -> sh_containers.ContainersSnapshot:
    root = make_root(
        tmp_path,
        {
            "bwa:0.7.18--he4a0461_0": 5,
            "bwa:0.7.18": 3,
            ".cvmfscatalog": 1,
            "notes.txt": 2,
        },
        dirs=("bin",),
    )
    for path in root.iterdir():
        os.utime(path, (86400, 86400))
    return sh_containers.read(root)


@pytest.mark.parametrize(
    ("entry", "expect"),
    [
        (
            "bwa:0.7.18--he4a0461_0",
            ("bwa", "0.7.18--he4a0461_0", "0.7.18", "he4a0461_0"),
        ),
        ("bwa:0.7.18", ("bwa", "0.7.18", "0.7.18", None)),
        ("samtools:1.2--0--1", ("samtools", "1.2--0--1", "1.2", "0--1")),
        ("a:b:c", ("a", "b:c", "b:c", None)),
        ("bin", ("bin", None, None, None)),
    ],
)
def test_split_name_tag_version_build(
    entry: str, expect: tuple[str, str | None, str | None, str | None]
) -> None:
    c = sh_containers._split(entry, 1, "t")
    got = (c.name, c.tag, c.version, c.build)
    assert got == expect


@pytest.mark.parametrize(
    ("version", "expect"),
    [
        ("1.2.3", 1),
        ("v2.0", 1),
        ("7", 1),
        ("1234567", 1),
        ("latest", 0),
        ("deadbeef", 0),
        ("1a2b3c4", 0),
        ("1.0.dev1", 0),
        ("2.0rc1", 0),
        ("1.0beta", 0),
        ("0.1-snapshot", 0),
        ("20.4a", None),
        ("compre", None),
        ("abc", None),
    ],
)
def test_is_release(version: str, expect: int | None) -> None:
    got = sh_containers._split(f"t:{version}", 1, "t").is_release
    assert got == expect


@pytest.mark.parametrize(
    ("entry", "kind", "release"),
    [
        ("bwa:1.0", "package", 1),
        ("mulled-v2-abc123:def456-0", "mulled", None),
        ("mulled-v1-abc123:1.0", "mulled", None),
        ("bjoern.txt", "other", None),
        ("mulled-v2-abc", "other", None),
        ("trailing:", "other", None),
    ],
)
def test_kind(entry: str, kind: str, release: int | None) -> None:
    c = sh_containers._split(entry, 1, "t")
    assert (c.kind, c.is_release) == (kind, release)


def test_not_mulled_when_name_merely_contains_prefix() -> None:
    got = sh_containers._split("my-mulled-v2-x:1.0", 1, "t").kind
    assert got == "package"


def test_tsv_format_sort_and_hidden_skipped(
    snapshot: sh_containers.ContainersSnapshot,
) -> None:
    got = snapshot.source_copy.decode()
    expect = (
        "entry\ttype\tsize_bytes\tmodified_at\n"
        "bin\td\t\t1970-01-02T00:00:00Z\n"
        "bwa:0.7.18\tf\t3\t1970-01-02T00:00:00Z\n"
        "bwa:0.7.18--he4a0461_0\tf\t5\t1970-01-02T00:00:00Z\n"
        "notes.txt\tf\t2\t1970-01-02T00:00:00Z\n"
    )
    assert got == expect


def test_rows_match_listing(snapshot: sh_containers.ContainersSnapshot) -> None:
    got = [
        (c.file_name, c.kind, c.size_bytes, c.modified_at) for c in snapshot.containers
    ]
    expect = [
        ("bin", "other", None, "1970-01-02T00:00:00Z"),
        ("bwa:0.7.18", "package", 3, "1970-01-02T00:00:00Z"),
        ("bwa:0.7.18--he4a0461_0", "package", 5, "1970-01-02T00:00:00Z"),
        ("notes.txt", "other", 2, "1970-01-02T00:00:00Z"),
    ]
    assert got == expect


def test_sorted_by_code_point(tmp_path: Path) -> None:
    root = make_root(tmp_path, {"b:1": 0, "B:1": 0, "a:1": 0, "_x:1": 0})
    got = [c.file_name for c in sh_containers.read(root).containers]
    assert got == ["B:1", "_x:1", "a:1", "b:1"]


def test_tabs_and_newlines_become_spaces(tmp_path: Path) -> None:
    root = make_root(tmp_path, {"a\tb:1\nc\rd": 0})
    snap = sh_containers.read(root)
    assert snap.source_copy.decode().splitlines()[1].startswith("a b:1 c d\tf\t0\t")
    assert snap.containers[0].file_name == "a\tb:1\nc\rd"


def test_info_hash_and_bytes_cover_source_copy(
    snapshot: sh_containers.ContainersSnapshot,
) -> None:
    info = snapshot.info
    assert info.hash == "sha256:" + hashlib.sha256(snapshot.source_copy).hexdigest()
    assert info.bytes == len(snapshot.source_copy)
    assert (info.name, info.record_count, info.record_unit) == (
        "galaxy-containers",
        4,
        "entries",
    )


def test_hash_changes_when_listing_changes(tmp_path: Path) -> None:
    root = make_root(tmp_path, {"a:1": 1})
    before = sh_containers.read(root).info.hash
    (root / "b:1").write_bytes(b"")
    assert sh_containers.read(root).info.hash != before


def test_not_hash_depends_on_read_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_root(tmp_path, {"a:1": 1})
    first = sh_containers.read(root)
    monkeypatch.setattr(sh_containers, "utc_now", lambda: "2000-01-01T00:00:00Z")
    second = sh_containers.read(root)
    assert first.info.hash == second.info.hash
    assert second.info.read_at == "2000-01-01T00:00:00Z"


def test_version_is_revision_attribute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_root(tmp_path, {"a:1": 1})
    monkeypatch.setattr(os, "getxattr", lambda path, name: b"14438\n", raising=False)
    assert sh_containers.read(root).info.version == "14438"


def test_version_unknown_without_attribute(tmp_path: Path) -> None:
    root = make_root(tmp_path, {"a:1": 1})
    assert sh_containers.read(root).info.version == "unknown"


def test_missing_folder_raises(tmp_path: Path) -> None:
    with pytest.raises(sh_base.SourceError, match="cannot read folder"):
        sh_containers.read(tmp_path / "nope")


def test_file_instead_of_folder_raises(tmp_path: Path) -> None:
    f = tmp_path / "f"
    f.write_text("x")
    with pytest.raises(sh_base.SourceError, match="cannot read folder"):
        sh_containers.read(f)


@pytest.mark.parametrize("files", [{}, {".cvmfscatalog": 0}])
def test_empty_folder_raises(tmp_path: Path, files: dict[str, int]) -> None:
    root = make_root(tmp_path, files)
    with pytest.raises(sh_base.SourceError, match="found none"):
        sh_containers.read(root)
