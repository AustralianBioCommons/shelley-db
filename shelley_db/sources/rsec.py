"""Read the RSEc content repository into rows for ``tool``, ``rsec_record`` and ``tool_edam``.

Records are grouped into tools by RSEc-Atlas's own merge (``shelley_db._vendor.
rsec_atlas_merge``): its ``scan_data_folders``, ``scan_imports`` and ``link_records``
make the groups, and the naming rule copied from its ``main()`` names them (or drops
them). This module only reads the member files for the column values.

Provenance (``docs/schema.md``, table ``source``):

- ``rsec-content``: ``version`` is the checked-out commit. ``hash`` and ``bytes`` cover
  the stdout of ``git -c core.quotePath=true ls-tree -r HEAD -- data imports``, which
  lists every blob id read. A checkout with changes under ``data/`` or ``imports/``
  (``git status --porcelain``) is refused, so the hash always describes what was read.
- ``rsec-atlas``: ``hash`` and ``bytes`` cover the upstream file, i.e. the vendored
  module without its header comment; the run stops if it differs from the pinned hash.

``rsec_record.record_id`` is the identifier RSEc-Atlas gives the record: the folder
name for bio.tools and BioContainers, the file-name id for Bioconda, Bioconductor and
Debian, and the lower-cased ``Suite_ID`` for Galaxy. ``tool.biotools_id`` is the
record's own ``biotoolsID`` (case kept, e.g. ``13Check_RNA`` in folder ``13check_rna``).

Beyond the Atlas, every ``data/`` folder's bare ``biocontainers.yaml`` and
``biocontainers.json`` (no folder-name prefix; the Atlas reads only
``<folder>.biocontainers.yaml``) are ``biocontainers`` records of the folder's tool,
after the named file (then ``.yaml`` before ``.json``) for the tool's columns. Its shape
differs: ``softwares: {<name>: {software, labels: {about.summary, about.home,
about.license, ...}, versions}}``; see ``_bare_software`` for which entry is read.

Also beyond the Atlas, any other ``.json`` in a ``data/`` folder (not
``*.oeb.metrics.json``) that parses to an object with a ``biotoolsID`` is a
``biotools`` record of the folder's tool (``bioplex_2.0/bioplex_2.0.json``), after the
named ``<folder>.biotools.json`` for the tool's columns, ``biotools_id`` and
``citation_count``; its EDAM terms are added. An unparsable one is skipped with a
warning.

A ``data/`` folder the Atlas rule drops (it holds none of the files the rule reads,
e.g. only a bare ``biocontainers.yaml`` or an untyped bio.tools ``.json``) is still a
tool, named after the folder, when it holds a file that becomes an ``rsec_record``
row. Folders holding none (Galaxy JSON-LD, extension-less BioImage files) are listed
in ``dropped_folders``. The run stops if a group without a folder would be dropped
while holding such a file.

``tool.citation_count`` sums bio.tools' ``publication[].metadata.citationCount``,
counting each publication once (entries sharing a DOI, PMID or PMCID are one). EDAM
rows come from bio.tools (with URIs), Galaxy and Debian (``topics`` and
``edam_scopes[].function``; labels only).
"""

from __future__ import annotations

import functools
import json
import logging
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from shelley_db.sources import base

log = logging.getLogger(__name__)

REPO_URL = "https://github.com/research-software-ecosystem/content"
DEFAULT_REF = "master"
CLONE_TIMEOUT = 1800

ATLAS_URL = "https://github.com/research-software-ecosystem/RSEc-Atlas"
ATLAS_COMMIT = "0de4c10802e1117b7d4baa62b0df69e42bffa840"
ATLAS_SHA256 = "74e00bf795b860b667c15f0ecbb3353f171ea8bc2166a1b649aeede0885ff88f"
_ATLAS_FILE = Path(__file__).parent.parent / "_vendor" / "rsec_atlas_merge.py"

# imports/ folders that scan_imports() lists; it fails if one is missing.
_IMPORT_FOLDERS = ("bioconductor", "bioconda", "galaxy", "debian-med")

# The ``rsec_record.record_type`` values.
RECORD_TYPES = (
    "biotools",
    "bioconductor",
    "bioconda",
    "galaxy",
    "biocontainers",
    "debian",
)

# BioContainers files not named after their folder, read as ``biocontainers`` records,
# in this order after the named one. The Atlas reads only
# ``<folder>.biocontainers.yaml``. A bare file has another shape:
# ``softwares: {<name>: {software, labels: {about.summary, ...}, versions}}``.
BARE_BIOCONTAINERS = ("biocontainers.yaml", "biocontainers.json")
_BARE = "biocontainers-bare"  # its shape, for the column lookups below

# A bio.tools record in an untyped ``.json`` file of a ``data/`` folder
# (``bioplex_2.0/bioplex_2.0.json``), read as a ``biotools`` record after the named
# ``<folder>.biotools.json``. Any ``.json`` there that the merge does not read, other
# than ``*.oeb.metrics.json``, that parses to an object with a text ``biotoolsID``.
_UNTYPED_BIOTOOLS = "biotools-untyped"
_BIOTOOLS = ("biotools", _UNTYPED_BIOTOOLS)

# Order in which records give a tool its name, description, homepage and licence.
_COLUMN_ORDER = (
    "biotools",
    _UNTYPED_BIOTOOLS,
    "bioconductor",
    "bioconda",
    "galaxy",
    "biocontainers",
    _BARE,
    "debian",
)

# Where each column's value sits in each record type (keys walked in order).
Keys = tuple[str | int, ...]
_NAME: dict[str, Keys] = {
    "biotools": ("name",),
    _UNTYPED_BIOTOOLS: ("name",),
    "bioconductor": ("Package",),
    "bioconda": ("package", "name"),
    "galaxy": ("Suite_ID",),
    "biocontainers": ("name",),
    _BARE: ("software",),
    "debian": ("package",),
}
_DESCRIPTION: dict[str, Keys] = {
    "biotools": ("description",),
    _UNTYPED_BIOTOOLS: ("description",),
    "bioconductor": ("Title",),
    "bioconda": ("about", "summary"),
    "galaxy": ("Description",),
    "biocontainers": ("description",),
    _BARE: ("labels", "about.summary"),
    "debian": ("descr", 0, "description"),
}
_HOMEPAGE: dict[str, Keys] = {
    "biotools": ("homepage",),
    _UNTYPED_BIOTOOLS: ("homepage",),
    "bioconductor": ("URL",),
    "bioconda": ("about", "home"),
    "galaxy": ("Homepage",),
    "biocontainers": ("home_url",),
    _BARE: ("labels", "about.home"),
    "debian": ("homepage",),
}
_LICENCE: dict[str, Keys] = {
    "biotools": ("license",),
    _UNTYPED_BIOTOOLS: ("license",),
    "bioconductor": ("License",),
    "bioconda": ("about", "license"),
    "biocontainers": ("license",),
    _BARE: ("labels", "about.license"),
    "debian": ("license",),
}


@dataclass(frozen=True)
class Tool:
    """One ``tool`` row (without ``tool_rowid``, which the loader assigns)."""

    tool_id: str
    name: str
    description: str | None
    homepage: str | None
    licence: str | None
    biotools_id: str | None
    citation_count: int | None


@dataclass(frozen=True)
class RsecRecord:
    """One ``rsec_record`` row: a content-repo file merged into a tool."""

    path: str
    tool_id: str
    record_type: str
    record_id: str


@dataclass(frozen=True)
class ToolEdam:
    """One ``tool_edam`` row."""

    tool_id: str
    kind: str
    term: str
    uri: str | None


@dataclass(frozen=True)
class RsecSnapshot:
    """Everything read from one RSEc commit.

    ``info`` is the ``rsec-content`` source row, ``atlas_info`` the ``rsec-atlas`` row.
    Lists are sorted (tools by ``tool_id``, records by ``path``, EDAM rows by
    ``tool_id``, ``kind``, ``term``). ``dropped_folders`` is not a table: it names the
    ``data/`` folders that are no tool (the Atlas rule drops them and they hold no
    file that is an ``rsec_record`` row), for the build report.
    """

    info: base.SourceInfo
    atlas_info: base.SourceInfo
    tools: list[Tool]
    rsec_records: list[RsecRecord]
    tool_edam: list[ToolEdam]
    dropped_folders: list[str]


# ---------------------------------------------------------------------------
# The vendored merge
# ---------------------------------------------------------------------------


@functools.cache
def _atlas() -> ModuleType:
    """Import the vendored merge, undoing the ``logging.basicConfig`` it runs on import."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    from shelley_db._vendor import rsec_atlas_merge

    for handler in root.handlers[:]:
        if handler not in handlers:
            root.removeHandler(handler)
    root.setLevel(level)
    return rsec_atlas_merge


def _atlas_info() -> base.SourceInfo:
    """The ``rsec-atlas`` row; checks the vendored file is still the pinned upstream."""
    text = _ATLAS_FILE.read_bytes()
    _, sep, upstream = text.partition(b"\n\n")
    digest = base.sha256(upstream)
    if not sep or digest != "sha256:" + ATLAS_SHA256:
        raise base.SourceError(
            f"rsec: {_ATLAS_FILE} is not upstream {ATLAS_COMMIT} below its header: "
            f"want sha256:{ATLAS_SHA256}, got {digest}"
        )
    return base.SourceInfo(
        name="rsec-atlas",
        title="RSEc-Atlas record merge (backend/merge_data_files.py)",
        path=ATLAS_URL,
        version=ATLAS_COMMIT,
        hash=digest,
        bytes=len(upstream),
        license_name="MIT",
        license_path=f"{ATLAS_URL}/blob/{ATLAS_COMMIT}/LICENSE",
        read_at=base.utc_now(),
        attribution=(
            "RSEc-Atlas merge_data_files.py, Copyright (c) 2024 Research Software "
            f"Ecosystem (RSEc), MIT, {ATLAS_URL}"
        ),
        record_count=1,
        record_unit="files",
    )


@contextmanager
def _quiet() -> Iterator[None]:
    """Mute the vendored script's per-folder INFO lines (about 43,000 of them)."""
    previous = logging.root.manager.disable
    logging.disable(logging.INFO)
    try:
        yield
    finally:
        logging.disable(previous)


Node = tuple[str, str]


@dataclass(frozen=True)
class _Group:
    tool_id: str | None  # None: the Atlas rule makes no tool of it
    folder: str | None
    records: list[Node]  # orphan import records, Atlas order


def _merge(
    content: Path,
) -> tuple[dict[str, list[Node]], dict[Any, str], dict[Node, Any], list[_Group]]:
    """Run the vendored grouping and naming on ``content``."""
    atlas = _atlas()
    setattr(atlas, "data_dir", str(content / "data"))  # noqa: B010 (module global)
    setattr(atlas, "imports_dir", str(content / "imports"))  # noqa: B010
    try:
        with _quiet():
            folders, record_files = atlas.scan_data_folders()
            held = {record for records in folders.values() for record in records}
            orphans = atlas.scan_imports(held)
            groups, _related, _ambiguous = atlas.link_records(
                folders, record_files, orphans
            )
            named = [_name_group(atlas, orphans, members) for _root, members in groups]
    except (
        OSError,
        ValueError,
        AttributeError,
        TypeError,
        KeyError,
        atlas.yaml.YAMLError,
    ) as exc:
        raise base.SourceError(
            f"rsec: the RSEc-Atlas merge failed on {content}: {exc!r}"
        ) from exc
    return folders, record_files, orphans, named


def _name_group(
    atlas: ModuleType, orphans: dict[Node, Any], members: list[Node]
) -> _Group:
    # Copied from RSEc-Atlas backend/merge_data_files.py main() at ATLAS_COMMIT (the
    # loop over groups, up to `if not metadata[0] ...: continue`): the data/ folder
    # names the tool when process_files_in_folder() finds a file it reads there;
    # otherwise the preferred record (SOURCE_PRIORITY, then id) names it
    # "<source>/<id>"; a group with neither, or a folder-less group whose records all
    # parse to nothing, is not a tool.
    folder_name = next((n[1] for n in members if n[0] == "data"), None)
    records = sorted(
        (n for n in members if n[0] != "data"),
        key=lambda n: (atlas.SOURCE_PRIORITY[n[0]], n[1]),
    )
    metadata = None
    if folder_name is not None:
        metadata = atlas.process_files_in_folder(
            os.path.join(atlas.data_dir, folder_name)
        )
    if metadata is not None:
        tool_name = folder_name
    elif records:
        tool_name = "/".join(records[0])
        metadata = (set(), {}, {})
    else:
        return _Group(None, folder_name, records)
    for record in records:
        file_path, data = orphans[record]
        fetched, page = atlas.parse_metadata(record[0], file_path, data)
        if fetched and page:
            atlas.add_record(metadata, record[0], fetched, page)
    if not metadata[0] and tool_name != folder_name:
        return _Group(None, folder_name, records)
    return _Group(tool_name, folder_name, records)


# ---------------------------------------------------------------------------
# Reading the member files
# ---------------------------------------------------------------------------


def _walk(data: Any, keys: Keys) -> Any:
    for key in keys:
        if isinstance(key, int):
            data = data[key] if isinstance(data, list) and len(data) > key else None
        else:
            data = data.get(key) if isinstance(data, dict) else None
    return data


def _text(data: Any, keys: Keys, where: str) -> str | None:
    """A text field; None when absent or blank. Other types are a shape error."""
    value = _walk(data, keys)
    if value is None:
        return None
    if not isinstance(value, str):
        field = ".".join(map(str, keys))
        raise base.SourceError(
            f"rsec: {where}: {field} is {type(value).__name__}, want text"
        )
    return value if value.strip() else None


def _first(members: list[tuple[str, Any, str]], fields: dict[str, Keys]) -> str | None:
    for record_type, data, path in members:
        keys = fields.get(record_type)
        if keys is not None:
            value = _text(data, keys, path)
            if value is not None:
                return value
    return None


def _bare_software(data: dict[str, Any], folder: str, where: str) -> dict[str, Any]:
    """The ``softwares`` entry of a bare ``biocontainers.yaml`` that describes ``folder``.

    The entry named like the folder (exactly, else the only case-insensitive match),
    else the only entry; ``{}`` when several entries leave it unclear (``HTSlib``
    holds ``htslib-test`` and ``tabix``), so no column is taken from a wrong one.
    """
    softwares = data.get("softwares")
    if not isinstance(softwares, dict) or not all(
        isinstance(s, dict) for s in softwares.values()
    ):
        raise base.SourceError(f"rsec: {where}: softwares is not an object of objects")
    entries: dict[str, dict[str, Any]] = {str(k): v for k, v in softwares.items()}
    same_case = [k for k in entries if k.lower() == folder.lower()]
    if folder in entries:
        return entries[folder]
    if len(same_case) == 1:
        return entries[same_case[0]]
    if len(entries) == 1:
        return next(iter(entries.values()))
    return {}


def _publication_ids(pub: Any) -> set[tuple[str, str]]:
    """The DOI (lower-cased), PMID and PMCID (upper-cased) of a bio.tools publication."""
    ids = set()
    for field in ("doi", "pmid", "pmcid"):
        value = _walk(pub, (field,))
        if isinstance(value, int | str) and not isinstance(value, bool):
            value = str(value).strip()
            if value:
                ids.add((field, value.lower() if field == "doi" else value.upper()))
    return ids


def _citations(data: dict[str, Any], where: str) -> int:
    """Sum ``citationCount`` over the record's publications, each publication once.

    Entries sharing a DOI, PMID or PMCID are one publication (transitively), counted
    with the largest count among them. Entries with no identifier count as they are.
    """
    total = 0
    publications: list[tuple[set[tuple[str, str]], int]] = []
    for pub in _list(data.get("publication"), where, "publication"):
        count = _walk(pub, ("metadata", "citationCount"))
        if count is None:
            count = 0
        elif not isinstance(count, int) or isinstance(count, bool):
            raise base.SourceError(
                f"rsec: {where}: citationCount {count!r} is not an integer"
            )
        ids = _publication_ids(pub)
        if not ids:
            total += count
            continue
        apart = []
        for other_ids, other_count in publications:
            if other_ids & ids:
                ids |= other_ids
                count = max(count, other_count)
            else:
                apart.append((other_ids, other_count))
        publications = [*apart, (ids, count)]
    return total + sum(count for _, count in publications)


def _list(value: Any, where: str, field: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise base.SourceError(
            f"rsec: {where}: {field} is {type(value).__name__}, want a list"
        )
    return value


def _edam(tool_id: str, members: list[tuple[str, Any, str]]) -> list[ToolEdam]:
    """EDAM terms of bio.tools (term and URI), Galaxy and Debian (labels only).

    A term repeated within the tool is kept once, from the first record in
    ``_COLUMN_ORDER`` (so a bio.tools URI wins over a label-only repeat).
    """
    rows: dict[tuple[str, str], ToolEdam] = {}

    def add(kind: str, term: Any, uri: Any, where: str) -> None:
        if (
            not isinstance(term, str)
            or not term.strip()
            or not isinstance(uri, str | None)
        ):
            raise base.SourceError(
                f"rsec: {where}: EDAM {kind} {term!r} {uri!r} has no usable term"
            )
        rows.setdefault((kind, term), ToolEdam(tool_id, kind, term, uri))

    def term_uri(item: Any, where: str) -> tuple[Any, Any]:
        if not isinstance(item, dict):
            raise base.SourceError(
                f"rsec: {where}: EDAM entry {item!r} is not an object"
            )
        return item.get("term"), item.get("uri")

    for record_type, data, path in members:
        if record_type in _BIOTOOLS:
            for fn in _list(data.get("function"), path, "function"):
                if not isinstance(fn, dict):
                    raise base.SourceError(
                        f"rsec: {path}: function entry is not an object"
                    )
                for item in _list(fn.get("operation"), path, "operation"):
                    add("operation", *term_uri(item, path), path)
            for item in _list(data.get("topic"), path, "topic"):
                add("topic", *term_uri(item, path), path)
        elif record_type == "galaxy":
            for term in _list(data.get("EDAM_operations"), path, "EDAM_operations"):
                add("operation", term, None, path)
            for term in _list(data.get("EDAM_topics"), path, "EDAM_topics"):
                add("topic", term, None, path)
        elif record_type == "debian":
            for term in _list(data.get("topics"), path, "topics"):
                add("topic", term, None, path)
            for scope in _list(data.get("edam_scopes"), path, "edam_scopes"):
                if not isinstance(scope, dict):
                    raise base.SourceError(
                        f"rsec: {path}: edam_scopes entry is not an object"
                    )
                function = scope.get("function")  # a list of labels, twice a label
                if isinstance(function, str):
                    function = [function]
                for term in _list(function, path, "edam_scopes.function"):
                    add("operation", term, None, path)
    return list(rows.values())


def _tool(tool_id: str, members: list[tuple[str, Any, str]]) -> Tool:
    biotools = [
        (data, path) for record_type, data, path in members if record_type in _BIOTOOLS
    ]
    biotools_id = citation_count = None
    if biotools:
        data, path = biotools[0]
        biotools_id = _text(data, ("biotoolsID",), path)
        citation_count = _citations(data, path)
    return Tool(
        tool_id=tool_id,
        name=_first(members, _NAME) or tool_id,
        description=_first(members, _DESCRIPTION),
        homepage=_first(members, _HOMEPAGE),
        licence=_first(members, _LICENCE),
        biotools_id=biotools_id,
        citation_count=citation_count,
    )


def _build(
    content: Path,
) -> tuple[list[Tool], list[RsecRecord], list[ToolEdam], list[str]]:
    atlas = _atlas()
    folders, record_files, orphans, groups = _merge(content)
    if not folders:
        raise base.SourceError(f"rsec: no tool folders under {content / 'data'}")

    def rel(path: str) -> str:
        return Path(path).relative_to(content).as_posix()

    def load(path: str) -> Any:
        try:
            data = atlas.load_data(path)
        except (ValueError, atlas.yaml.YAMLError) as exc:
            raise base.SourceError(f"rsec: cannot parse {rel(path)}: {exc}") from exc
        if not isinstance(data, dict):
            raise base.SourceError(
                f"rsec: {rel(path)} holds {type(data).__name__}, want an object"
            )
        return data

    def untyped_biotools(folder: Path, held: set[str]) -> list[tuple[str, Any]]:
        """(path, data) of the untyped bio.tools ``.json`` files of a folder."""
        out = []
        for path in sorted(folder.iterdir()):
            name = path.name
            if not name.endswith(".json") or name in held:
                continue
            if name in BARE_BIOCONTAINERS:
                continue
            if name.endswith(".oeb.metrics.json") or not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                log.warning("RSEc: skipping unreadable %s: %s", rel(str(path)), exc)
                continue
            if isinstance(data, dict) and isinstance(data.get("biotoolsID"), str):
                out.append((str(path), data))
        return out

    def files_of(group: _Group) -> list[tuple[str, str, str, Any, str]]:
        """(path, record_type, record_id, data, shape) of a group's rsec_record files.

        ``shape`` names the layout for the column lookups (``_COLUMN_ORDER``).
        """
        out = []
        if group.folder is not None:
            held = set()
            for record in folders[group.folder]:
                path = record_files[(group.folder, record)]
                held.add(Path(path).name)
                out.append((path, record[0], record[1], None, record[0]))
            folder = content / "data" / group.folder
            for path, data in untyped_biotools(folder, held):
                out.append((path, "biotools", group.folder, data, _UNTYPED_BIOTOOLS))
            # The named file, which the Atlas reads, and the bare ones, which it does
            # not; _COLUMN_ORDER puts the named one first for the tool's columns.
            for name, shape in (
                (f"{group.folder}.biocontainers.yaml", "biocontainers"),
                *((bare, _BARE) for bare in BARE_BIOCONTAINERS),
            ):
                if (folder / name).is_file():
                    out.append(
                        (str(folder / name), "biocontainers", group.folder, None, shape)
                    )
        for record in group.records:
            path, data = orphans[record]
            out.append((path, record[0], record[1], data, record[0]))
        return out

    tools: list[Tool] = []
    records: list[RsecRecord] = []
    edam: list[ToolEdam] = []
    dropped: list[str] = []
    untyped = 0  # untyped bio.tools records, which the merge does not read
    for group in groups:
        files = files_of(group)
        tool_id = group.tool_id
        if tool_id is None:
            if group.folder is None:
                if files:
                    raise base.SourceError(
                        f"rsec: the RSEc-Atlas rule makes no tool of a group with "
                        f"no data/ folder that holds {rel(files[0][0])}; refusing "
                        "to drop it"
                    )
                continue
            if not files:
                dropped.append(group.folder)
                continue
            # A folder the Atlas rule drops but that holds a record we read (only a
            # bare biocontainers.yaml/.json or an untyped bio.tools .json) is a tool
            # named after the folder.
            tool_id = group.folder
        members = []
        for path, record_type, record_id, data, shape in files:
            if record_type not in RECORD_TYPES:
                raise base.SourceError(
                    f"rsec: unknown record type {record_type!r} for {rel(path)}"
                )
            if data is None:
                data = load(path)
            if shape == _BARE:
                data = _bare_software(data, record_id, rel(path))
            if shape == _UNTYPED_BIOTOOLS:
                untyped += 1
            members.append((shape, data, rel(path)))
            records.append(RsecRecord(rel(path), tool_id, record_type, record_id))
        members.sort(key=_member_order)
        tools.append(_tool(tool_id, members))
        edam.extend(_edam(tool_id, members))

    _unique([t.tool_id for t in tools], "tool_id")
    _unique([r.path for r in records], "rsec_record path")
    held = {
        (folder, record) for folder, records_ in folders.items() for record in records_
    }
    if len(held) + len(orphans) + untyped != sum(
        r.record_type != "biocontainers" for r in records
    ):
        raise base.SourceError(
            "rsec: some merged records did not become rsec_record rows"
        )
    if not tools:
        raise base.SourceError(f"rsec: the merge of {content} gave no tools")
    tools.sort(key=lambda t: t.tool_id)
    records.sort(key=lambda r: r.path)
    edam.sort(key=lambda e: (e.tool_id, e.kind, e.term))
    return tools, records, edam, sorted(dropped)


def _member_order(member: tuple[str, Any, str]) -> tuple[int, int, str]:
    """Sort key giving the order in which a tool's records fill its columns."""
    shape, _data, path = member
    name = Path(path).name
    bare = BARE_BIOCONTAINERS.index(name) if shape == _BARE else 0
    return _COLUMN_ORDER.index(shape), bare, path


def _unique(values: list[str], what: str) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise base.SourceError(f"rsec: {what} {value!r} occurs twice")
        seen.add(value)


# ---------------------------------------------------------------------------
# Fetching and provenance
# ---------------------------------------------------------------------------


def _git(args: list[str], cwd: Path | None = None, timeout: int = 300) -> bytes:
    cmd = ["git", "-c", "core.quotePath=true", *args]
    try:
        done = subprocess.run(
            cmd, cwd=cwd, capture_output=True, check=True, timeout=timeout
        )
    except subprocess.CalledProcessError as exc:
        err = exc.stderr.decode(errors="replace").strip()
        raise base.SourceError(f"rsec: `{' '.join(cmd)}` failed: {err}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise base.SourceError(f"rsec: `{' '.join(cmd)}` failed: {exc}") from exc
    return done.stdout


def _clone(ref: str, dest: Path) -> None:
    log.info("Sparse-cloning %s@%s into %s", REPO_URL, ref, dest)
    _git(
        ["clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse",
         "--branch", ref, REPO_URL, str(dest)],
        timeout=CLONE_TIMEOUT,
    )  # fmt: skip
    _git(["sparse-checkout", "set", "data", "imports"], cwd=dest, timeout=CLONE_TIMEOUT)


def _check_layout(content: Path) -> None:
    for sub in ("data", "imports", *(f"imports/{f}" for f in _IMPORT_FOLDERS)):
        if not (content / sub).is_dir():
            raise base.SourceError(f"rsec: {content} has no {sub}/ folder")


def _content_info(content: Path, record_count: int) -> base.SourceInfo:
    commit = _git(["rev-parse", "HEAD"], cwd=content).decode().strip()
    listing = _git(["ls-tree", "-r", "HEAD", "--", "data", "imports"], cwd=content)
    return base.SourceInfo(
        name="rsec-content",
        title="Research Software Ecosystem content",
        path=REPO_URL,
        version=commit,
        hash=base.sha256(listing),
        bytes=len(listing),
        license_name="CC-BY-4.0",
        license_path="https://creativecommons.org/licenses/by/4.0/",
        read_at=base.utc_now(),
        attribution=f"Research Software Ecosystem content, CC BY 4.0, {REPO_URL}",
        record_count=record_count,
        record_unit="merged tools",
    )


def _read_checkout(content: Path) -> RsecSnapshot:
    _check_layout(content)
    dirty = _git(["status", "--porcelain", "--", "data", "imports"], cwd=content)
    if dirty.strip():
        first = dirty.decode(errors="replace").splitlines()[0]
        raise base.SourceError(
            f"rsec: {content} has changes not in HEAD, e.g. {first!r}"
        )
    atlas_info = _atlas_info()
    tools, records, edam, dropped = _build(content)
    log.info(
        "RSEc: %d tools, %d records, %d EDAM rows, %d folders dropped (no record file)",
        len(tools), len(records), len(edam), len(dropped),
    )  # fmt: skip
    return RsecSnapshot(
        info=_content_info(content, len(tools)),
        atlas_info=atlas_info,
        tools=tools,
        rsec_records=records,
        tool_edam=edam,
        dropped_folders=dropped,
    )


def read(
    ref: str = DEFAULT_REF,
    *,
    workdir: Path | None = None,
    content_dir: Path | None = None,
) -> RsecSnapshot:
    """Read RSEc at branch or tag ``ref``. Raises ``SourceError``; never partial data.

    ``content_dir``: an existing git checkout of the content repo to read instead of
    cloning (``ref`` is then ignored). ``workdir``: clone into ``workdir/content`` and
    keep it; without it the clone goes to a temporary folder that is deleted.
    """
    if content_dir is not None:
        return _read_checkout(Path(content_dir))
    if workdir is not None:
        dest = Path(workdir) / "content"
        _clone(ref, dest)
        return _read_checkout(dest)
    tmp = Path(tempfile.mkdtemp(prefix="shelley-rsec-"))
    try:
        _clone(ref, tmp / "content")
        return _read_checkout(tmp / "content")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
