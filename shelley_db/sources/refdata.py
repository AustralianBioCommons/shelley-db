"""Galaxy reference data: the ``.loc`` files on CVMFS and the XML that names their columns.

Reads every regular file in ``<root>/managed/location/`` and ``<root>/byhand/location/``
except names starting with ``.``. Each folder's ``tool_data_table_conf.xml`` is read for
column names and is not loaded as a data file. Only those two folders are read, never
the data the ``path`` columns point to.

Rows: every line that is not blank and does not start with ``#``. Fields are split on
tabs, unchanged (a trailing ``\\r`` is dropped). Files that no XML table names keep their
fields by position, with no column names.

Hash: ``source.hash`` is the ``sha256`` of the ``sha256sum``-format manifest
(``<hex>  <relative path>\\n``, sorted by path) of every file read, the two XML files
included, as ``docs/schema.md`` defines. ``source.bytes`` is the manifest's size.

``source_copy`` maps ``data/sources/galaxy-refdata/<relative path>`` to the file's bytes,
for the same files (data files and both XML files).
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from shelley_db.sources.base import (
    SourceError,
    SourceInfo,
    cvmfs_revision,
    sha256,
    utc_now,
)

NAME = "galaxy-refdata"
FOLDERS = ("managed", "byhand")
XML_NAME = "tool_data_table_conf.xml"
COPY_PREFIX = "data/sources/galaxy-refdata/"
NAMED_COLUMNS = ("value", "dbkey", "name", "path")


@dataclass(frozen=True)
class RefdataFile:
    file_id: int
    path: str
    sha256: str
    row_count: int


@dataclass(frozen=True)
class RefdataTable:
    table_name: str
    file_id: int


@dataclass(frozen=True)
class RefdataRow:
    row_id: int
    file_id: int
    line_no: int
    value: str | None
    dbkey: str | None
    name: str | None
    path: str | None


@dataclass(frozen=True)
class RefdataField:
    row_id: int
    position: int
    column_name: str | None
    value: str


@dataclass(frozen=True)
class RefdataSnapshot:
    info: SourceInfo
    files: list[RefdataFile]
    tables: list[RefdataTable]
    rows: list[RefdataRow]
    fields: list[RefdataField]
    source_copy: dict[str, bytes]


def _parse_xml(data: bytes, where: str) -> list[tuple[str, list[str], list[str]]]:
    """Return ``(table_name, columns, file paths)`` for each ``<table>`` element."""
    try:
        tree = ET.fromstring(data)
    except ET.ParseError as err:
        raise SourceError(f"{NAME}: {where} is not valid XML: {err}") from err
    out: list[tuple[str, list[str], list[str]]] = []
    for table in tree.iter("table"):
        name = table.get("name")
        if not name:
            raise SourceError(f"{NAME}: {where} has a <table> with no name")
        columns_el = table.find("columns")
        text = columns_el.text if columns_el is not None and columns_el.text else ""
        columns = [c.strip() for c in text.split(",")] if text.strip() else []
        paths = [f.get("path", "") for f in table.findall("file")]
        out.append((name, columns, [p for p in paths if p]))
    return out


def _decode(data: bytes, rel: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as err:
        raise SourceError(f"{NAME}: {rel} is not UTF-8 text: {err}") from err


def read(root: Path = Path("/cvmfs/data.galaxyproject.org")) -> RefdataSnapshot:
    """Read both ``location/`` folders under ``root``; raise ``SourceError`` on any problem."""
    contents: dict[str, bytes] = {}
    xml_rels: list[str] = []
    for folder in FOLDERS:
        loc_dir = root / folder / "location"
        if not loc_dir.is_dir():
            raise SourceError(f"{NAME}: expected folder {loc_dir}, not found")
        xml_path = loc_dir / XML_NAME
        if not xml_path.is_file():
            raise SourceError(f"{NAME}: expected {xml_path}, not found")
        try:
            for entry in sorted(loc_dir.iterdir()):
                if entry.name.startswith(".") or not entry.is_file():
                    continue
                contents[f"{folder}/location/{entry.name}"] = entry.read_bytes()
        except OSError as err:
            raise SourceError(f"{NAME}: cannot read {loc_dir}: {err}") from err
        xml_rels.append(f"{folder}/location/{XML_NAME}")

    data_rels = sorted(r for r in contents if r not in xml_rels)
    if not any(r.endswith(".loc") for r in data_rels):
        raise SourceError(
            f"{NAME}: no .loc files under {root}/{{managed,byhand}}/location"
        )

    # table definitions: file path -> (table names, columns)
    file_tables: dict[str, list[tuple[str, list[str]]]] = {}
    for xml_rel in xml_rels:
        for table, xml_cols, paths in _parse_xml(contents[xml_rel], xml_rel):
            for p in paths:
                rel = "/".join(PurePosixPath(p).parts[-3:])
                if rel not in contents or rel in xml_rels:
                    continue  # named but missing
                file_tables.setdefault(rel, []).append((table, xml_cols))

    files: list[RefdataFile] = []
    tables: list[RefdataTable] = []
    rows: list[RefdataRow] = []
    fields: list[RefdataField] = []
    row_id = 0
    for file_id, rel in enumerate(data_rels, start=1):
        data = contents[rel]
        defs = file_tables.get(rel, [])
        columns: list[str] = defs[0][1] if defs else []
        for table, cols in defs[1:]:
            if cols != columns:
                raise SourceError(
                    f"{NAME}: {rel} is served by tables with different columns: "
                    f"{defs[0][0]} {columns} vs {table} {cols}"
                )
        seen: set[str] = set()
        for table, _ in defs:
            if table not in seen:
                seen.add(table)
                tables.append(RefdataTable(table, file_id))
        count = 0
        for line_no, line in enumerate(_decode(data, rel).split("\n"), start=1):
            line = line.rstrip("\r")
            if not line.strip() or line.startswith("#"):
                continue
            row_id += 1
            count += 1
            named: dict[str, str | None] = dict.fromkeys(NAMED_COLUMNS)
            for pos, value in enumerate(line.split("\t")):
                col = columns[pos] if pos < len(columns) else None
                if col in named and named[col] is None:
                    named[col] = value
                fields.append(RefdataField(row_id, pos, col, value))
            rows.append(
                RefdataRow(
                    row_id,
                    file_id,
                    line_no,
                    named["value"],
                    named["dbkey"],
                    named["name"],
                    named["path"],
                )
            )
        files.append(RefdataFile(file_id, rel, hashlib.sha256(data).hexdigest(), count))

    manifest = "".join(
        f"{hashlib.sha256(contents[r]).hexdigest()}  {r}\n" for r in sorted(contents)
    ).encode()
    info = SourceInfo(
        name=NAME,
        title="Galaxy reference data location files on CVMFS",
        path=str(root),
        version=cvmfs_revision(root),
        hash=sha256(manifest),
        bytes=len(manifest),
        license_name=None,
        license_path=None,
        read_at=utc_now(),
        attribution=(
            "Galaxy Project reference data (data.galaxyproject.org), via CVMFS; no licence stated"
        ),
        record_count=len(rows),
        record_unit="data rows",
    )
    source_copy = {COPY_PREFIX + r: contents[r] for r in sorted(contents)}
    return RefdataSnapshot(info, files, tables, rows, fields, source_copy)
