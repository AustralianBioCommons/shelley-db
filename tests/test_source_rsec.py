"""Tests for shelley_db.sources.rsec (offline; a tiny RSEc content repo is built here)."""

import json
import subprocess
from pathlib import Path

import pytest

from shelley_db.sources import base as sh_base
from shelley_db.sources import rsec as sh_rsec

BIOTOOLS_BWA = {
    "biotoolsID": "bwa",
    "name": "BWA",
    "description": "Fast, accurate aligner for short reads",
    "homepage": "http://bio-bwa.sourceforge.net",
    "license": "MIT",
    "function": [
        {
            "operation": [
                {
                    "term": "Read mapping",
                    "uri": "http://edamontology.org/operation_3198",
                }
            ]
        }
    ],
    "topic": [{"term": "Mapping", "uri": "http://edamontology.org/topic_0102"}],
    "publication": [
        {"doi": "10.1/a", "metadata": {"citationCount": 10}},
        {"doi": "10.1/b", "metadata": {"citationCount": 5}},
        {"doi": "10.1/c"},
    ],
}

# Path in the content repo -> file text. Groups made by the RSEc-Atlas merge:
#   bwa: its data/ folder plus an imports/ Galaxy suite whose bio.tool_ID is bwa
#   bioconda/10x_bamtofastq: two imports/ records, Galaxy names the Bioconda package
#   bioconductor/limma: Bioconductor and its bioconductor-limma Bioconda package
#   debian/nodesc: a Debian package with no description
#   BLAST: a folder with only a bare biocontainers.yaml, which the Atlas rule drops
CONTENT = {
    "data/bwa/bwa.biotools.json": json.dumps(BIOTOOLS_BWA),
    "data/bwa/bioconda_bwa.yaml": "package:\n  name: bwa\nabout:\n  summary: BWA from Bioconda\n",
    "data/bwa/bwa.biocontainers.yaml": "name: bwa\ndescription: BWA container\n",
    "data/bwa/bwa.oeb.metrics.json": "{}",
    "data/BLAST/biocontainers.yaml": "name: blast\n",
    "imports/bioconda/bioconda_bwa.yaml": "package:\n  name: bwa\n",
    "imports/bioconda/bioconda_10x_bamtofastq.yaml": (
        "package:\n  name: 10x_bamtofastq\nabout:\n  summary: BAM to FASTQ\n"
        "  home: https://github.com/10XGenomics/bamtofastq\n  license: MIT\n"
    ),
    "imports/bioconda/bioconda_bioconductor-limma.yaml": "package:\n  name: bioconductor-limma\n",
    "imports/bioconductor/limma.bioconductor.json": json.dumps(
        {
            "Package": "limma",
            "Title": "Linear Models for Microarray Data",
            "License": "GPL (>=2)",
        }
    ),
    "imports/bioconductor/limma.bioconductor.citation.html": "<p>cite</p>",
    "imports/galaxy/bwa_suite.galaxy.json": json.dumps(
        {
            "Suite_ID": "bwa_suite",
            "Description": "Galaxy wrappers for BWA",
            "bio.tool_ID": "bwa",
            "EDAM_operations": ["Read mapping", "Sequence alignment"],
            "EDAM_topics": [],
        }
    ),
    "imports/galaxy/10x_bamtofastq.galaxy.json": json.dumps(
        {
            "Suite_ID": "10x_bamtofastq",
            "Description": "Galaxy wrapper",
            "Suite_conda_package": "10x_bamtofastq",
            "EDAM_operations": [],
            "EDAM_topics": ["Sequencing"],
        }
    ),
    "imports/debian-med/nodesc.debian.yaml": "package: nodesc\nlicense: unknown\ndescription_md5: 0a\n",
    "imports/biii/x.biii.json": "{}",
}


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _repo(root: Path, files: dict[str, str]) -> Path:
    """Write ``files`` under ``root`` and commit them on branch master."""
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "init", "--quiet", "--initial-branch=master")
    _git(root, "add", "--all")
    _git(root, "commit", "--quiet", "--message", "fixture")
    return root


@pytest.fixture(autouse=True)
def _git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate git from the user's config and give commits an author."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@example.org")


@pytest.fixture
def content(tmp_path: Path) -> Path:
    return _repo(tmp_path / "content", CONTENT)


@pytest.fixture
def snapshot(content: Path) -> sh_rsec.RsecSnapshot:
    return sh_rsec.read(content_dir=content)


def test_read_tool_ids(snapshot: sh_rsec.RsecSnapshot) -> None:
    got = [t.tool_id for t in snapshot.tools]
    expect = ["bioconda/10x_bamtofastq", "bioconductor/limma", "bwa", "debian/nodesc"]
    assert got == expect


def test_read_drops_folder_atlas_drops(snapshot: sh_rsec.RsecSnapshot) -> None:
    got = snapshot.dropped_folders
    expect = ["BLAST"]
    assert got == expect


def test_not_read_drops_folder_with_records(snapshot: sh_rsec.RsecSnapshot) -> None:
    got = "bwa" in snapshot.dropped_folders
    assert got is False


@pytest.mark.parametrize(
    ("tool_id", "expect"),
    [
        (
            "bwa",
            [
                ("data/bwa/bioconda_bwa.yaml", "bioconda", "bwa"),
                ("data/bwa/bwa.biocontainers.yaml", "biocontainers", "bwa"),
                ("data/bwa/bwa.biotools.json", "biotools", "bwa"),
                ("imports/galaxy/bwa_suite.galaxy.json", "galaxy", "bwa_suite"),
            ],
        ),
        (
            "bioconda/10x_bamtofastq",
            [
                (
                    "imports/bioconda/bioconda_10x_bamtofastq.yaml",
                    "bioconda",
                    "10x_bamtofastq",
                ),
                (
                    "imports/galaxy/10x_bamtofastq.galaxy.json",
                    "galaxy",
                    "10x_bamtofastq",
                ),
            ],
        ),
        (
            "bioconductor/limma",
            [
                (
                    "imports/bioconda/bioconda_bioconductor-limma.yaml",
                    "bioconda",
                    "bioconductor-limma",
                ),
                (
                    "imports/bioconductor/limma.bioconductor.json",
                    "bioconductor",
                    "limma",
                ),
            ],
        ),
        (
            "debian/nodesc",
            [("imports/debian-med/nodesc.debian.yaml", "debian", "nodesc")],
        ),
    ],
)
def test_read_rsec_records(
    snapshot: sh_rsec.RsecSnapshot, tool_id: str, expect: list[tuple[str, str, str]]
) -> None:
    got = [
        (r.path, r.record_type, r.record_id)
        for r in snapshot.rsec_records
        if r.tool_id == tool_id
    ]
    assert got == expect


def test_not_read_rsec_records_for_unmerged_files(
    snapshot: sh_rsec.RsecSnapshot,
) -> None:
    # held by data/bwa, not a merge input, or not a record type of the schema
    paths = {r.path for r in snapshot.rsec_records}
    got = paths & {
        "imports/bioconda/bioconda_bwa.yaml",
        "imports/biii/x.biii.json",
        "data/bwa/bwa.oeb.metrics.json",
        "data/BLAST/biocontainers.yaml",
        "imports/bioconductor/limma.bioconductor.citation.html",
    }
    assert got == set()


@pytest.mark.parametrize(
    ("tool_id", "expect"),
    [
        (
            "bwa",
            sh_rsec.Tool(
                tool_id="bwa",
                name="BWA",
                description="Fast, accurate aligner for short reads",
                homepage="http://bio-bwa.sourceforge.net",
                licence="MIT",
                biotools_id="bwa",
                citation_count=15,
            ),
        ),
        (
            "bioconda/10x_bamtofastq",
            sh_rsec.Tool(
                tool_id="bioconda/10x_bamtofastq",
                name="10x_bamtofastq",
                description="BAM to FASTQ",
                homepage="https://github.com/10XGenomics/bamtofastq",
                licence="MIT",
                biotools_id=None,
                citation_count=None,
            ),
        ),
        (
            "bioconductor/limma",
            sh_rsec.Tool(
                tool_id="bioconductor/limma",
                name="limma",
                description="Linear Models for Microarray Data",
                homepage=None,
                licence="GPL (>=2)",
                biotools_id=None,
                citation_count=None,
            ),
        ),
        (
            "debian/nodesc",
            sh_rsec.Tool(
                tool_id="debian/nodesc",
                name="nodesc",
                description=None,
                homepage=None,
                licence="unknown",
                biotools_id=None,
                citation_count=None,
            ),
        ),
    ],
)
def test_read_tool_row(
    snapshot: sh_rsec.RsecSnapshot, tool_id: str, expect: sh_rsec.Tool
) -> None:
    got = next(t for t in snapshot.tools if t.tool_id == tool_id)
    assert got == expect


def test_read_tool_edam(snapshot: sh_rsec.RsecSnapshot) -> None:
    got = [(e.tool_id, e.kind, e.term, e.uri) for e in snapshot.tool_edam]
    expect = [
        ("bioconda/10x_bamtofastq", "topic", "Sequencing", None),
        ("bwa", "operation", "Read mapping", "http://edamontology.org/operation_3198"),
        ("bwa", "operation", "Sequence alignment", None),
        ("bwa", "topic", "Mapping", "http://edamontology.org/topic_0102"),
    ]
    assert got == expect


def test_read_source_rows(content: Path, snapshot: sh_rsec.RsecSnapshot) -> None:
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "HEAD", "--", "data", "imports"],
        cwd=content,
        check=True,
        capture_output=True,
    ).stdout
    info, atlas = snapshot.info, snapshot.atlas_info
    got = (
        info.name,
        info.version,
        info.hash,
        info.bytes,
        info.license_name,
        info.record_count,
        info.record_unit,
        atlas.name,
        atlas.version,
        atlas.hash,
        atlas.bytes,
        atlas.license_name,
    )
    expect = (
        "rsec-content",
        _git(content, "rev-parse", "HEAD"),
        sh_base.sha256(listing),
        len(listing),
        "CC-BY-4.0",
        4,
        "merged tools",
        "rsec-atlas",
        "0de4c10802e1117b7d4baa62b0df69e42bffa840",
        "sha256:74e00bf795b860b667c15f0ecbb3353f171ea8bc2166a1b649aeede0885ff88f",
        32603,
        "MIT",
    )
    assert got == expect


def test_read_clones_into_workdir(
    content: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sh_rsec, "REPO_URL", content.as_uri())
    snap = sh_rsec.read("master", workdir=tmp_path / "work")
    got = (
        [t.tool_id for t in snap.tools],
        (tmp_path / "work/content/data/bwa").is_dir(),
    )
    expect = (
        ["bioconda/10x_bamtofastq", "bioconductor/limma", "bwa", "debian/nodesc"],
        True,
    )
    assert got == expect


def test_not_read_keeps_clone_without_workdir(
    content: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scratch = tmp_path / "scratch"
    monkeypatch.setattr(sh_rsec, "REPO_URL", content.as_uri())
    monkeypatch.setattr(sh_rsec.tempfile, "mkdtemp", lambda prefix: str(scratch))
    sh_rsec.read("master")
    got = scratch.exists()
    assert got is False


def _without(path: str) -> dict[str, str]:
    return {k: v for k, v in CONTENT.items() if not k.startswith(path)}


@pytest.mark.parametrize(
    ("files", "match"),
    [
        (_without("data/"), "has no data/ folder"),
        (_without("imports/"), "has no imports/ folder"),
        (_without("imports/galaxy/"), "has no imports/galaxy/ folder"),
        (
            {"data/BLAST/biocontainers.yaml": "name: blast\n"}
            | {
                f"imports/{d}/keep": ""
                for d in ("bioconda", "bioconductor", "galaxy", "debian-med")
            },
            "gave no tools",
        ),
        (
            CONTENT | {"data/bwa/bwa.biotools.json": json.dumps([BIOTOOLS_BWA])},
            "holds list, want an object",
        ),
        (
            CONTENT
            | {
                "data/bwa/bwa.biotools.json": json.dumps(
                    BIOTOOLS_BWA | {"description": 7}
                )
            },
            "description is int, want text",
        ),
        (
            CONTENT
            | {
                "data/bwa/bwa.biotools.json": json.dumps(
                    BIOTOOLS_BWA | {"topic": [{"uri": "x"}]}
                )
            },
            "has no usable term",
        ),
        (
            CONTENT | {"data/bwa/bwa.biocontainers.yaml": "name: [bwa\n"},
            "RSEc-Atlas merge failed",
        ),
        (
            # a Galaxy file not named after its folder: a merge record the Atlas
            # rule would drop with the folder
            CONTENT | {"data/odd/other.galaxy.json": json.dumps({"Suite_ID": "other"})},
            "refusing to drop it",
        ),
    ],
)
def test_read_raises_source_error(
    tmp_path: Path, files: dict[str, str], match: str
) -> None:
    root = _repo(tmp_path / "content", files)
    with pytest.raises(sh_base.SourceError, match=match):
        sh_rsec.read(content_dir=root)


def test_read_raises_on_uncommitted_change(content: Path) -> None:
    (content / "data/bwa/bwa.biotools.json").write_text("{}", encoding="utf-8")
    with pytest.raises(sh_base.SourceError, match="has changes not in HEAD"):
        sh_rsec.read(content_dir=content)


def test_read_raises_on_clone_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sh_rsec, "REPO_URL", (tmp_path / "missing").as_uri())
    with pytest.raises(sh_base.SourceError, match="git -c core.quotePath=true clone"):
        sh_rsec.read("master", workdir=tmp_path / "work")
