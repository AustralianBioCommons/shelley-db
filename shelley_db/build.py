"""Read every source and write the SQLite catalogue plus the text exports.

The layout, columns and file formats are in ``docs/schema.md`` (sections 5, 6, 10, 11).
Order of work: read all sources (any failure stops before a file is touched), load a
temporary database in the output folder, check it, ``os.replace`` it onto
``shelley.db``, and only then write ``data/export`` and ``data/sources``.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import shutil
import sqlite3
import subprocess
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from shelley_db import __version__
from shelley_db.sources import base, containers, eessi, refdata, rsec

log = logging.getLogger("shelley_db.build")

SCHEMA_VERSION = 1
DB_NAME = "shelley.db"
CONTRIBUTORS = (
    ("Alvin Wonys", "NULL", "creator"),
    ("Frederick Jaya", "frederick.jaya@sydney.edu.au", "creator"),
    ("Frederick Jaya", "frederick.jaya@sydney.edu.au", "contact"),
)
SOURCES_COPY_PREFIX = "data/"
CONTAINERS_COPY = "sources/galaxy-containers.tsv"
EESSI_COPY = "sources/eessi/eessi_api_metadata_software.json"

NOTICE = """\
# Third-party source copies

The files in this folder are copies of third-party data, kept for provenance so that
each weekly build can be compared with what it read.

- The Galaxy containers listing, the Galaxy reference data and the EESSI metadata come
  from upstreams that state no licence.
- The `description` text in the EESSI file derives from EasyBuild easyconfigs, which are
  licensed GPL-2.0.
- The CC BY 4.0 licence of shelley-db covers this project's compilation only. It does
  not cover the upstream content in these files.
- All rights in the upstream content stay with the original holders.
"""

_EXPORT_QUERIES: dict[str, tuple[Sequence[str], str]] = {
    "tools.tsv": (
        (
            "tool_id",
            "name",
            "licence",
            "homepage",
            "biotools_id",
            "operations",
            "topics",
            "description",
        ),
        "SELECT t.tool_id, t.name, t.licence, t.homepage, t.biotools_id, "
        "s.operations, s.topics, t.description "
        "FROM tool t JOIN tool_search s USING (tool_rowid)",
    ),
    "containers.tsv": (
        ("file_name", "name", "tag", "version", "build", "is_release", "kind"),
        "SELECT file_name, name, tag, version, build, is_release, kind FROM container",
    ),
    "sources.tsv": (
        tuple(f.name for f in dataclasses.fields(base.SourceInfo)),
        "SELECT " + ", ".join(f.name for f in dataclasses.fields(base.SourceInfo)) + " "
        "FROM source",
    ),
}


class BuildError(Exception):
    """A loaded database failed a check; nothing was published."""


@dataclass
class BuildReport:
    version: str
    db_path: Path
    table_counts: dict[str, int] = field(default_factory=dict)
    source_counts: dict[str, tuple[int, str]] = field(default_factory=dict)
    dropped_folders: list[str] = field(default_factory=list)
    data_written: bool = False


@dataclass(frozen=True)
class Snapshots:
    containers: containers.ContainersSnapshot
    refdata: refdata.RefdataSnapshot
    eessi: eessi.EessiSnapshot
    rsec: rsec.RsecSnapshot

    def source_infos(self) -> list[base.SourceInfo]:
        return [
            self.containers.info,
            self.refdata.info,
            self.eessi.info,
            self.rsec.info,
            self.rsec.atlas_info,
        ]


def schema_sql() -> str:
    """The DDL shipped as package data."""
    return resources.files("shelley_db").joinpath("schema.sql").read_text("utf-8")


def default_version() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def generator_commit(env: dict[str, str] | None = None) -> str | None:
    """``GITHUB_SHA``, else read-only ``git rev-parse HEAD`` of this repo, else None."""
    env = dict(os.environ) if env is None else env
    if env.get("GITHUB_SHA"):
        return env["GITHUB_SHA"]
    try:
        done = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or None


def build_run_url(env: dict[str, str] | None = None) -> str | None:
    env = dict(os.environ) if env is None else env
    server, repo, run = (
        env.get("GITHUB_SERVER_URL"),
        env.get("GITHUB_REPOSITORY"),
        env.get("GITHUB_RUN_ID"),
    )
    if server and repo and run:
        return f"{server}/{repo}/actions/runs/{run}"
    return None


def read_sources(
    *,
    rsec_ref: str = rsec.DEFAULT_REF,
    rsec_content: Path | None = None,
    workdir: Path | None = None,
) -> Snapshots:
    """Read the four sources in turn. Any ``SourceError`` propagates."""
    log.info("reading galaxy-containers")
    cont = containers.read()
    log.info("reading galaxy-refdata")
    ref = refdata.read()
    log.info("reading eessi")
    ees = eessi.read()
    log.info("reading rsec (this clones the content repo unless --rsec-content)")
    rs = rsec.read(rsec_ref, workdir=workdir, content_dir=rsec_content)
    return Snapshots(cont, ref, ees, rs)


def _insert(con: sqlite3.Connection, table: str, rows: Sequence[Any]) -> None:
    if not rows:
        return
    names = [f.name for f in dataclasses.fields(rows[0])]
    marks = ", ".join("?" for _ in names)
    con.executemany(
        f"INSERT INTO {table} ({', '.join(names)}) VALUES ({marks})",
        [dataclasses.astuple(r) for r in rows],
    )


def meta_rows(
    version: str, started_at: str, created: str, env: dict[str, str] | None = None
) -> list[tuple[str, str]]:
    """The ``meta`` rows. Keys with no value (commit, run URL) are left out.

    The three ``embedding_*`` keys are added by the embedding step (phase 5).
    """
    rows = [
        ("name", "shelley-db"),
        ("title", "shelley-db catalogue of bioinformatics tools"),
        ("version", version),
        ("created", created),
        ("license_name", "CC-BY-4.0"),
        ("license_path", "https://creativecommons.org/licenses/by/4.0/"),
        ("schema_version", str(SCHEMA_VERSION)),
        ("build_started_at", started_at),
        ("generator", f"shelley-db {__version__}"),
    ]
    for key, value in (
        ("build_run_url", build_run_url(env)),
        ("generator_commit", generator_commit(env)),
    ):
        if value is not None:
            rows.append((key, value))
    return rows


def add_embeddings(con: sqlite3.Connection) -> None:
    """Phase 5 seam: fill ``tool_embedding`` and the ``embedding_*`` meta keys.

    Does nothing yet; the table stays empty.
    """
    log.info("embeddings: skipped (phase 5), tool_embedding stays empty")


def load(
    con: sqlite3.Connection, snaps: Snapshots, meta: list[tuple[str, str]]
) -> None:
    """Create the schema and load every table."""
    con.executescript(schema_sql())
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    con.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta)
    con.executemany(
        "INSERT INTO contributor (title, email, role) VALUES (?, ?, ?)", CONTRIBUTORS
    )
    _insert(con, "source", snaps.source_infos())
    _insert(con, "tool", snaps.rsec.tools)
    _insert(con, "rsec_record", snaps.rsec.rsec_records)
    _insert(con, "tool_edam", snaps.rsec.tool_edam)
    _insert(con, "container", snaps.containers.containers)
    _insert(con, "eessi_module", snaps.eessi.modules)
    _insert(con, "eessi_arch", snaps.eessi.arches)
    _insert(con, "eessi_arch_map", snaps.eessi.arch_map)
    _insert(con, "eessi_extension", snaps.eessi.extensions)
    _insert(con, "refdata_file", snaps.refdata.files)
    _insert(con, "refdata_table", snaps.refdata.tables)
    _insert(con, "refdata_row", snaps.refdata.rows)
    _insert(con, "refdata_field", snaps.refdata.fields)
    log.info("indexing tool_fts")
    con.execute("INSERT INTO tool_fts (tool_fts) VALUES ('rebuild')")
    add_embeddings(con)


def _count(con: sqlite3.Connection, table: str) -> int:
    return int(con.execute(f"SELECT count(*) FROM {table}").fetchone()[0])


def check(con: sqlite3.Connection, snaps: Snapshots, report: BuildReport) -> None:
    """Compare row counts with the snapshots and ``source.record_count``; run SQLite checks."""
    expected: dict[str, int] = {
        "tool": len(snaps.rsec.tools),
        "rsec_record": len(snaps.rsec.rsec_records),
        "tool_edam": len(snaps.rsec.tool_edam),
        "container": len(snaps.containers.containers),
        "eessi_module": len(snaps.eessi.modules),
        "eessi_arch": len(snaps.eessi.arches),
        "eessi_arch_map": len(snaps.eessi.arch_map),
        "eessi_extension": len(snaps.eessi.extensions),
        "refdata_file": len(snaps.refdata.files),
        "refdata_table": len(snaps.refdata.tables),
        "refdata_row": len(snaps.refdata.rows),
        "refdata_field": len(snaps.refdata.fields),
        "contributor": len(CONTRIBUTORS),
        "source": len(snaps.source_infos()),
        "tool_fts_docsize": len(snaps.rsec.tools),
        "tool_embedding": 0,
    }
    problems: list[str] = []
    for table, want in expected.items():
        got = _count(con, table)
        report.table_counts[table] = got
        if got != want:
            problems.append(f"{table}: loaded {got}, snapshot has {want}")
    unit_table = {
        containers.SOURCE_NAME: "container",
        refdata.NAME: "refdata_row",
        "eessi": "eessi_module",
        snaps.rsec.info.name: "tool",
    }
    for info in snaps.source_infos():
        src_table = unit_table.get(info.name)
        if src_table is None:
            continue  # rsec-atlas counts a file, which has no table
        got = report.table_counts[src_table]
        report.source_counts[info.name] = (got, info.record_unit)
        if got != info.record_count:
            problems.append(
                f"{info.name}: source.record_count is {info.record_count}, "
                f"{src_table} has {got}"
            )
        stored = con.execute(
            "SELECT record_count FROM source WHERE name = ?", (info.name,)
        ).fetchone()
        if stored is None or stored[0] != got:
            problems.append(f"{info.name}: source row does not match {src_table}")
    report.source_counts[snaps.rsec.atlas_info.name] = (
        snaps.rsec.atlas_info.record_count,
        snaps.rsec.atlas_info.record_unit,
    )
    if problems:
        raise BuildError("count mismatch: " + "; ".join(problems))
    integrity = [r[0] for r in con.execute("PRAGMA integrity_check")]
    if integrity != ["ok"]:
        raise BuildError(f"integrity_check failed: {integrity[:5]}")
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        raise BuildError(
            f"foreign_key_check failed: {len(fk)} violations, e.g. {fk[0]}"
        )
    version = con.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        raise BuildError(f"user_version is {version}, want {SCHEMA_VERSION}")


def write_database(
    out_dir: Path, snaps: Snapshots, version: str, started_at: str, report: BuildReport
) -> Path:
    """Load a temp file in ``out_dir``, check it, replace ``shelley.db``. All or nothing."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".shelley.", suffix=".db.tmp", dir=out_dir)
    os.close(fd)
    tmp = Path(tmp_name)
    final = out_dir / DB_NAME
    try:
        con = sqlite3.connect(tmp)
        try:
            con.execute("PRAGMA foreign_keys = ON")
            meta = meta_rows(version, started_at, base.utc_now())
            load(con, snaps, meta)
            con.commit()
            check(con, snaps, report)
        finally:
            con.close()
        tmp.chmod(0o644)
        os.replace(tmp, final)
    except BaseException:
        for leftover in (tmp, Path(f"{tmp}-journal")):
            leftover.unlink(missing_ok=True)
        raise
    return final


# ---------------------------------------------------------------------------
# Text exports and source copies
# ---------------------------------------------------------------------------


def tsv_text(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    """The section 10 format: NULL empty, tab/CR/LF to a space, code-point row order."""

    def cell(value: Any) -> str:
        if value is None:
            return ""
        text = str(value)
        for ch in "\t\r\n":
            text = text.replace(ch, " ")
        return text

    lines = sorted(tuple(cell(v) for v in row) for row in rows)
    return "".join("\t".join(r) + "\n" for r in [tuple(header), *lines])


def _write_tree(root: Path, files: dict[str, bytes]) -> None:
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def write_data(db_path: Path, data_dir: Path, snaps: Snapshots) -> None:
    """Replace ``data_dir/export`` and ``data_dir/sources`` with fresh files."""
    export: dict[str, bytes] = {}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        for name, (header, sql) in _EXPORT_QUERIES.items():
            export[name] = tsv_text(header, con.execute(sql)).encode("utf-8")
    finally:
        con.close()
    copies: dict[str, bytes] = {
        CONTAINERS_COPY: snaps.containers.source_copy,
        EESSI_COPY: snaps.eessi.source_copy,
        "sources/NOTICE.md": NOTICE.encode("utf-8"),
    }
    for rel, data in snaps.refdata.source_copy.items():
        if not rel.startswith(SOURCES_COPY_PREFIX):
            raise BuildError(f"refdata copy path {rel!r} is outside data/")
        copies[rel.removeprefix(SOURCES_COPY_PREFIX)] = data

    data_dir.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".stage.", dir=data_dir))
    try:
        _write_tree(stage / "export", export)
        _write_tree(stage, copies)
        for sub in ("export", "sources"):
            target = data_dir / sub
            if target.exists():
                shutil.rmtree(target)
            os.replace(stage / sub, target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def build(
    out_dir: Path,
    data_dir: Path,
    *,
    version: str | None = None,
    rsec_ref: str = rsec.DEFAULT_REF,
    rsec_content: Path | None = None,
    workdir: Path | None = None,
    no_data: bool = False,
) -> BuildReport:
    """Run the whole build. Raises ``SourceError`` or ``BuildError``; publishes nothing then."""
    started_at = base.utc_now()
    version = version or default_version()
    snaps = read_sources(rsec_ref=rsec_ref, rsec_content=rsec_content, workdir=workdir)
    report = BuildReport(
        version=version,
        db_path=Path(out_dir) / DB_NAME,
        dropped_folders=list(snaps.rsec.dropped_folders),
    )
    log.info("loading %s", report.db_path)
    db_path = write_database(Path(out_dir), snaps, version, started_at, report)
    if no_data:
        log.info("--no-data: exports and source copies not written")
    else:
        log.info("writing text exports and source copies to %s", data_dir)
        write_data(db_path, Path(data_dir), snaps)
        report.data_written = True
    for name, (count, unit) in sorted(report.source_counts.items()):
        log.info("source %s: %d %s", name, count, unit)
    if report.dropped_folders:
        log.info("rsec: %d folders are no tool", len(report.dropped_folders))
    return report
