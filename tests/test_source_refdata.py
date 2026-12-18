"""Tests for the Galaxy reference-data source, on sample folders built in tmp_path."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from shelley_db.sources import base as sd_base
from shelley_db.sources import refdata as sd_refdata

BYHAND_XML = """<?xml version="1.0"?>
<tables>
    <table name="all_fasta" comment_char="#">
        <columns>value, dbkey, name, path</columns>
        <file path="/cvmfs/data.galaxyproject.org/byhand/location/all_fasta.loc" />
    </table>
    <table name="bowtie_indexes">
        <columns>value, dbkey, name, path</columns>
        <file path="/cvmfs/data.galaxyproject.org/byhand/location/bowtie.loc" />
    </table>
    <table name="tophat_indexes">
        <columns>value, dbkey, name, path</columns>
        <file path="/cvmfs/data.galaxyproject.org/byhand/location/bowtie.loc" />
    </table>
    <table name="gone">
        <columns>value, path</columns>
        <file path="/cvmfs/data.galaxyproject.org/byhand/location/missing.txt" />
    </table>
</tables>
"""
MANAGED_XML = '<tables><table name="all_fasta"><columns>a</columns></table></tables>'

ALL_FASTA = (
    "# comment\nhg38\thg38\tHuman\t/x/hg38.fa\n\nmm10\tmm10\tMouse\t/x/mm10.fa\textra\n"
)
BOWTIE = "a\tb\tc\td\n"
LOOSE = "one\ttwo\nthree\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    byhand = tmp_path / "byhand" / "location"
    managed = tmp_path / "managed" / "location"
    byhand.mkdir(parents=True)
    managed.mkdir(parents=True)
    (byhand / "tool_data_table_conf.xml").write_text(BYHAND_XML)
    (managed / "tool_data_table_conf.xml").write_text(MANAGED_XML)
    (byhand / "all_fasta.loc").write_text(ALL_FASTA)
    (byhand / "bowtie.loc").write_text(BOWTIE)
    (byhand / "loose.loc").write_text("#only comment\n")
    (managed / "builds.txt").write_text(LOOSE)
    (managed / ".cvmfscatalog").write_bytes(b"\x00")
    return tmp_path


def test_files_exclude_xml_and_hidden(root: Path) -> None:
    snap = sd_refdata.read(root)
    got = [(f.file_id, f.path, f.row_count) for f in snap.files]
    expect = [
        (1, "byhand/location/all_fasta.loc", 2),
        (2, "byhand/location/bowtie.loc", 1),
        (3, "byhand/location/loose.loc", 0),
        (4, "managed/location/builds.txt", 2),
    ]
    assert got == expect


def test_not_load_xml_as_data(root: Path) -> None:
    snap = sd_refdata.read(root)
    got = [f.path for f in snap.files if f.path.endswith(".xml")]
    assert got == []


def test_tables_two_tables_one_file_and_missing_file_skipped(root: Path) -> None:
    snap = sd_refdata.read(root)
    got = [(t.table_name, t.file_id) for t in snap.tables]
    expect = [("all_fasta", 1), ("bowtie_indexes", 2), ("tophat_indexes", 2)]
    assert got == expect


def test_rows_map_named_columns_and_skip_comments_and_blanks(root: Path) -> None:
    snap = sd_refdata.read(root)
    got = [
        (r.file_id, r.line_no, r.value, r.dbkey, r.name, r.path) for r in snap.rows[:2]
    ]
    expect = [
        (1, 2, "hg38", "hg38", "Human", "/x/hg38.fa"),
        (1, 4, "mm10", "mm10", "Mouse", "/x/mm10.fa"),
    ]
    assert got == expect


def test_fields_extra_field_has_no_column_name(root: Path) -> None:
    snap = sd_refdata.read(root)
    got = [(f.position, f.column_name, f.value) for f in snap.fields if f.row_id == 2]
    expect = [
        (0, "value", "mm10"),
        (1, "dbkey", "mm10"),
        (2, "name", "Mouse"),
        (3, "path", "/x/mm10.fa"),
        (4, None, "extra"),
    ]
    assert got == expect


def test_rows_in_file_no_xml_names_keep_fields_by_position(root: Path) -> None:
    snap = sd_refdata.read(root)
    loose = [r for r in snap.rows if r.file_id == 4]
    got_rows = [(r.line_no, r.value, r.dbkey, r.name, r.path) for r in loose]
    got_fields = [
        (f.position, f.column_name, f.value)
        for f in snap.fields
        if f.row_id == loose[1].row_id
    ]
    assert got_rows == [(1, None, None, None, None), (2, None, None, None, None)]
    assert got_fields == [(0, None, "three")]


def test_short_row_keeps_fewer_fields(tmp_path: Path) -> None:
    for folder in sd_refdata.FOLDERS:
        (tmp_path / folder / "location").mkdir(parents=True)
        (tmp_path / folder / "location" / "tool_data_table_conf.xml").write_text(
            MANAGED_XML
        )
    (tmp_path / "byhand/location/a.loc").write_text("x\ty\r\n")
    snap = sd_refdata.read(tmp_path)
    got = [(f.position, f.value) for f in snap.fields]
    assert got == [(0, "x"), (1, "y")]


def test_conflicting_columns_for_one_file_stop(root: Path) -> None:
    xml = root / "byhand/location/tool_data_table_conf.xml"
    xml.write_text(
        BYHAND_XML.replace(
            "<columns>value, dbkey, name, path</columns>\n"
            '        <file path="/cvmfs/data.galaxyproject.org/byhand/location/bowtie.loc" />\n'
            '    </table>\n    <table name="gone">',
            "<columns>value, other</columns>\n"
            '        <file path="/cvmfs/data.galaxyproject.org/byhand/location/bowtie.loc" />\n'
            '    </table>\n    <table name="gone">',
        )
    )
    with pytest.raises(sd_base.SourceError, match="different columns"):
        sd_refdata.read(root)


def test_source_copy_is_verbatim_and_complete(root: Path) -> None:
    snap = sd_refdata.read(root)
    prefix = "data/sources/galaxy-refdata/"
    got = sorted(snap.source_copy)
    expect = [
        prefix + "byhand/location/all_fasta.loc",
        prefix + "byhand/location/bowtie.loc",
        prefix + "byhand/location/loose.loc",
        prefix + "byhand/location/tool_data_table_conf.xml",
        prefix + "managed/location/builds.txt",
        prefix + "managed/location/tool_data_table_conf.xml",
    ]
    assert got == expect
    assert (
        snap.source_copy[prefix + "byhand/location/all_fasta.loc"] == ALL_FASTA.encode()
    )


def test_hash_is_sha256_of_sorted_manifest(root: Path) -> None:
    snap = sd_refdata.read(root)
    lines = []
    for rel in sorted(
        p.relative_to(snap.info.path) for p in root.rglob("*") if p.is_file()
    ):
        if rel.name.startswith("."):
            continue
        digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}\n")
    manifest = "".join(lines).encode()
    assert snap.info.hash == "sha256:" + hashlib.sha256(manifest).hexdigest()
    assert snap.info.bytes == len(manifest)


def test_hash_changes_when_a_file_changes(root: Path) -> None:
    before = sd_refdata.read(root).info.hash
    (root / "byhand/location/bowtie.loc").write_text(BOWTIE + "e\n")
    assert sd_refdata.read(root).info.hash != before


def test_info(root: Path) -> None:
    info = sd_refdata.read(root).info
    got = (info.name, info.record_count, info.record_unit)
    assert got == ("galaxy-refdata", 5, "data rows")


def test_missing_folder(tmp_path: Path) -> None:
    with pytest.raises(sd_base.SourceError, match="not found"):
        sd_refdata.read(tmp_path)


def test_missing_xml(root: Path) -> None:
    (root / "managed/location/tool_data_table_conf.xml").unlink()
    with pytest.raises(sd_base.SourceError, match="tool_data_table_conf.xml"):
        sd_refdata.read(root)


def test_bad_xml(root: Path) -> None:
    (root / "byhand/location/tool_data_table_conf.xml").write_text("<tables><table")
    with pytest.raises(sd_base.SourceError, match="not valid XML"):
        sd_refdata.read(root)


def test_no_loc_files(root: Path) -> None:
    for p in root.rglob("*.loc"):
        p.unlink()
    with pytest.raises(sd_base.SourceError, match="no .loc files"):
        sd_refdata.read(root)


def test_not_utf8(root: Path) -> None:
    (root / "byhand/location/bowtie.loc").write_bytes(b"\xff\xfe\n")
    with pytest.raises(sd_base.SourceError, match="not UTF-8"):
        sd_refdata.read(root)
