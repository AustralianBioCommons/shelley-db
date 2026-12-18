"""Tests for the loader: tables, FTS, atomic write, count checks, exports and the CLI."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from shelley_db import build as sh_build
from shelley_db import cli as sh_cli
from shelley_db.sources import base as sh_base
from shelley_db.sources import containers as sh_containers
from shelley_db.sources import eessi as sh_eessi
from shelley_db.sources import refdata as sh_refdata
from shelley_db.sources import rsec as sh_rsec

ROOT = Path(__file__).resolve().parents[1]


def info(name: str, count: int, unit: str) -> sh_base.SourceInfo:
    return sh_base.SourceInfo(
        name=name,
        title=f"title {name}",
        path=f"path/{name}",
        version="v1",
        hash="sha256:" + "ab" * 32,
        bytes=10,
        license_name=None,
        license_path=None,
        read_at="2026-12-18T00:00:00Z",
        attribution=None,
        record_count=count,
        record_unit=unit,
    )


@pytest.fixture
def snaps() -> sh_build.Snapshots:
    cont = sh_containers.ContainersSnapshot(
        info("galaxy-containers", 2, "entries"),
        [
            sh_containers.Container(
                "bwa:0.7.18--h1_0",
                "bwa",
                "0.7.18--h1_0",
                "0.7.18",
                "h1_0",
                1,
                "package",
                5,
                "2026-01-01T00:00:00Z",
            ),
            sh_containers.Container(
                "bin", "bin", None, None, None, None, "other", None, None
            ),
        ],
        b"entry\ttype\tsize_bytes\tmodified_at\nbin\td\t\t\n",
    )
    ref = sh_refdata.RefdataSnapshot(
        info("galaxy-refdata", 1, "data rows"),
        [sh_refdata.RefdataFile(1, "byhand/location/a.loc", "00" * 32, 1)],
        [sh_refdata.RefdataTable("bwa_indexes", 1)],
        [sh_refdata.RefdataRow(1, 1, 1, "hg38", "hg38", "Human", "/x")],
        [sh_refdata.RefdataField(1, 0, "value", "hg38")],
        {
            "data/sources/galaxy-refdata/byhand/location/a.loc": b"hg38\n",
            "data/sources/galaxy-refdata/byhand/location/tool_data_table_conf.xml": b"<x/>",
        },
    )
    ees = sh_eessi.EessiSnapshot(
        info("eessi", 1, "module versions"),
        [
            sh_eessi.EessiModule(
                1,
                "2023.06",
                "BWA/0.7.18",
                "BWA",
                "0.7.18",
                "",
                "GCCcore",
                "12.3.0",
                None,
                "Aligner",
            )
        ],
        [sh_eessi.EessiArch(1, "x86_64/amd/zen3", "")],
        [sh_eessi.EessiArchMap("2023.06", "x86_64/amd/zen5", "x86_64/amd/zen4")],
        [sh_eessi.EessiExtension(1, 0, "r", "Seurat", "5.0.1")],
        b'{"a": 1}\n',
    )
    rs = sh_rsec.RsecSnapshot(
        info("rsec-content", 2, "merged tools"),
        info("rsec-atlas", 1, "files"),
        [
            sh_rsec.Tool(
                "bwa", "BWA", "Fast aligner\tfor reads", None, "MIT", "bwa", 3
            ),
            sh_rsec.Tool("zeta", "Zeta", None, None, None, None, None),
        ],
        [sh_rsec.RsecRecord("data/bwa/bwa.biotools.json", "bwa", "biotools", "bwa")],
        [
            sh_rsec.ToolEdam("bwa", "operation", "Read mapping", "http://e/1"),
            sh_rsec.ToolEdam("bwa", "topic", "Mapping", None),
        ],
        ["Odd"],
    )
    return sh_build.Snapshots(cont, ref, ees, rs)


@pytest.fixture
def fake_read(monkeypatch: pytest.MonkeyPatch, snaps: sh_build.Snapshots) -> None:
    monkeypatch.setattr(sh_containers, "read", lambda *a, **k: snaps.containers)
    monkeypatch.setattr(sh_refdata, "read", lambda *a, **k: snaps.refdata)
    monkeypatch.setattr(sh_eessi, "read", lambda *a, **k: snaps.eessi)
    monkeypatch.setattr(sh_rsec, "read", lambda *a, **k: snaps.rsec)


def query(db: Path, sql: str) -> list[tuple]:
    con = sqlite3.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_schema_file_matches_doc() -> None:
    doc = (ROOT / "docs" / "schema.md").read_text("utf-8")
    section = doc.split("## 5. DDL")[1].split("## 6.")[0]
    block = re.search(r"```sql\n(.*?)```", section, re.S)
    assert block is not None
    got = sh_build.schema_sql()
    assert got == block.group(1)


@pytest.mark.usefixtures("fake_read")
def test_build_loads_every_table(tmp_path: Path) -> None:
    report = sh_build.build(tmp_path / "out", tmp_path / "data", version="2026-12-18")
    db = tmp_path / "out" / "shelley.db"
    got = {t: query(db, f"SELECT count(*) FROM {t}")[0][0] for t in report.table_counts}
    expect = {
        "tool": 2, "rsec_record": 1, "tool_edam": 2, "container": 2,
        "eessi_module": 1, "eessi_arch": 1, "eessi_arch_map": 1,
        "eessi_extension": 1, "refdata_file": 1, "refdata_table": 1,
        "refdata_row": 1, "refdata_field": 1, "contributor": 2, "source": 5,
        "tool_fts_docsize": 2, "tool_embedding": 0,
    }  # fmt: skip
    assert got == expect
    assert query(db, "PRAGMA user_version") == [(1,)]
    assert query(db, "PRAGMA integrity_check") == [("ok",)]
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["shelley.db"]
    assert report.source_counts["rsec-atlas"] == (1, "files")


@pytest.mark.usefixtures("fake_read")
def test_fts_finds_tool_by_operation_and_stem(tmp_path: Path) -> None:
    sh_build.build(tmp_path / "out", tmp_path / "data", no_data=True)
    got = query(
        tmp_path / "out" / "shelley.db",
        "SELECT t.tool_id FROM tool_fts JOIN tool t ON t.tool_rowid = tool_fts.rowid "
        "WHERE tool_fts MATCH 'mapped'",
    )
    assert got == [("bwa",)]


@pytest.mark.usefixtures("fake_read")
def test_meta_and_contributor_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_SHA", "abc123")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "42")
    sh_build.build(tmp_path / "out", tmp_path / "data", version="2026-12-18")
    db = tmp_path / "out" / "shelley.db"
    meta = dict(query(db, "SELECT key, value FROM meta"))
    assert meta["version"] == "2026-12-18"
    assert meta["schema_version"] == "1"
    assert meta["generator_commit"] == "abc123"
    assert meta["build_run_url"] == "https://github.com/o/r/actions/runs/42"
    assert meta["license_name"] == "CC-BY-4.0"
    assert "embedding_model" not in meta
    got = query(db, "SELECT title, email, role FROM contributor ORDER BY role")
    assert got == [
        ("Frederick Jaya", "frederick.jaya@sydney.edu.au", "contact"),
        ("Frederick Jaya", "frederick.jaya@sydney.edu.au", "creator"),
    ]


def test_build_run_url_absent_without_env() -> None:
    assert sh_build.build_run_url({}) is None
    assert sh_build.build_run_url({"GITHUB_RUN_ID": "1"}) is None


@pytest.mark.usefixtures("fake_read")
def test_failing_source_keeps_existing_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "shelley.db").write_bytes(b"old")

    def boom(*a: object, **k: object) -> None:
        raise sh_base.SourceError("eessi: down")

    monkeypatch.setattr(sh_eessi, "read", boom)
    with pytest.raises(sh_base.SourceError, match="eessi: down"):
        sh_build.build(out, tmp_path / "data")
    assert (out / "shelley.db").read_bytes() == b"old"
    assert [p.name for p in out.iterdir()] == ["shelley.db"]


@pytest.mark.usefixtures("fake_read")
def test_count_mismatch_fails_and_leaves_no_file(
    tmp_path: Path, snaps: sh_build.Snapshots, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = sh_containers.ContainersSnapshot(
        info("galaxy-containers", 99, "entries"),
        snaps.containers.containers,
        snaps.containers.source_copy,
    )
    monkeypatch.setattr(sh_containers, "read", lambda *a, **k: bad)
    out = tmp_path / "out"
    with pytest.raises(sh_build.BuildError, match="galaxy-containers.*99"):
        sh_build.build(out, tmp_path / "data")
    assert list(out.iterdir()) == []
    assert not (tmp_path / "data").exists()


def test_tsv_text_format_rules() -> None:
    got = sh_build.tsv_text(
        ["a", "b"],
        [("é", "x"), ("z", None), ("e", "t\tab\r\nline"), ("\U0001f600", 1), ("", "q")],
    )
    expect = "a\tb\n\tq\ne\tt ab  line\nz\t\né\tx\n\U0001f600\t1\n"
    assert got == expect


@pytest.mark.usefixtures("fake_read")
def test_data_files_written_with_format(tmp_path: Path) -> None:
    sh_build.build(tmp_path / "out", tmp_path / "data")
    data = tmp_path / "data"
    got = (data / "export" / "tools.tsv").read_text("utf-8")
    assert got == (
        "tool_id\tname\tlicence\thomepage\tbiotools_id\toperations\ttopics\tdescription\n"
        "bwa\tBWA\tMIT\t\tbwa\tRead mapping\tMapping\tFast aligner for reads\n"
        "zeta\tZeta\t\t\t\t\t\t\n"
    )
    assert (data / "export" / "containers.tsv").read_text().splitlines() == [
        "file_name\tname\ttag\tversion\tbuild\tis_release\tkind",
        "bin\tbin\t\t\t\t\tother",
        "bwa:0.7.18--h1_0\tbwa\t0.7.18--h1_0\t0.7.18\th1_0\t1\tpackage",
    ]
    assert (data / "export" / "sources.tsv").read_text().count("\n") == 6
    assert (
        (data / "sources" / "galaxy-containers.tsv").read_bytes().startswith(b"entry")
    )
    assert (data / "sources" / "eessi" / "eessi_api_metadata_software.json").exists()
    assert (
        data / "sources/galaxy-refdata/byhand/location/a.loc"
    ).read_bytes() == b"hg38\n"
    assert "provenance" in (data / "sources" / "NOTICE.md").read_text()
    assert b"\r" not in (data / "export" / "tools.tsv").read_bytes()


@pytest.mark.usefixtures("fake_read")
def test_stale_data_files_removed(tmp_path: Path) -> None:
    data = tmp_path / "data"
    stale = data / "sources" / "galaxy-refdata" / "byhand" / "location" / "old.loc"
    stale.parent.mkdir(parents=True)
    stale.write_text("gone")
    (data / "other.txt").write_text("kept")
    sh_build.build(tmp_path / "out", data)
    assert not stale.exists()
    assert (data / "other.txt").read_text() == "kept"
    assert sorted(p.name for p in data.iterdir()) == ["export", "other.txt", "sources"]


@pytest.mark.usefixtures("fake_read")
def test_no_data_skips_data_dir(tmp_path: Path) -> None:
    sh_build.build(tmp_path / "out", tmp_path / "data", no_data=True)
    assert not (tmp_path / "data").exists()


def test_cli_exit_code_on_source_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*a: object, **k: object) -> None:
        raise sh_base.SourceError("galaxy-containers: no mount")

    monkeypatch.setattr(sh_containers, "read", boom)
    got = sh_cli.main(["build", "--out", str(tmp_path / "o"), "--no-data"])
    assert got == 1
    assert "galaxy-containers: no mount" in capsys.readouterr().err


@pytest.mark.usefixtures("fake_read")
def test_cli_success(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    got = sh_cli.main(
        ["build", "--out", str(tmp_path / "o"), "--data-dir", str(tmp_path / "d")]
    )
    assert got == 0
    assert (tmp_path / "o" / "shelley.db").exists()
