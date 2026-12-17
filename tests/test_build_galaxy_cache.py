"""Tests for shelley_db.scripts.build_galaxy_cache.scan_entries."""

from pathlib import Path

import pytest

from shelley_db.scripts import build_galaxy_cache as sh_galaxy


@pytest.fixture
def mount(tmp_path: Path) -> Path:
    root = tmp_path / "all"
    root.mkdir()
    for name in ("samtools:1.21--h50ea8bc_3", "bin", "mulled-v2-abc123:deadbeef-0"):
        (root / name).write_bytes(b"sif")
    return root


@pytest.mark.parametrize(
    ("entry_name", "tool_name", "tag"),
    [
        ("samtools:1.21--h50ea8bc_3", "samtools", "1.21--h50ea8bc_3"),  # tagged
        ("bin", "bin", None),  # untagged
        ("mulled-v2-abc123:deadbeef-0", "mulled-v2-abc123", "deadbeef-0"),  # mulled
    ],
)
def test_scan_entries_splits_tool_and_tag(
    mount: Path, entry_name: str, tool_name: str, tag: str | None
) -> None:
    by_name = {e["entry_name"]: e for e in sh_galaxy.scan_entries(mount)}

    got = (by_name[entry_name]["tool_name"], by_name[entry_name]["tag"])
    expect = (tool_name, tag)
    assert got == expect


def test_scan_entries_records_path_and_size(mount: Path) -> None:
    by_name = {e["entry_name"]: e for e in sh_galaxy.scan_entries(mount)}

    got = (by_name["bin"]["path"], by_name["bin"]["size_bytes"])
    expect = (str(mount / "bin"), 3)
    assert got == expect


def test_scan_entries_returns_nothing_for_empty_folder(tmp_path: Path) -> None:
    assert sh_galaxy.scan_entries(tmp_path) == []


def test_scan_entries_raises_for_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        sh_galaxy.scan_entries(tmp_path / "absent")
