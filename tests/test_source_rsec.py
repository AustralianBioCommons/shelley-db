"""Tests for shelley_db.sources.rsec (offline; a tiny RSEc content repo is built here)."""

import json
import logging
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
# Folders the Atlas rule drops, as it reads none of their files:
#   BLAST, HTSlib: only a bare biocontainers.yaml, kept as tools
#   odd: a Galaxy file not named after the folder, kept as a tool
#   p.r.e.s.s: a bio.tools record in an untyped .json, kept as a tool
#   nanosv: only a bare biocontainers.json, kept as a tool
#   notes, imagej2: a .json that is not bio.tools, Galaxy JSON-LD; still dropped
# samtools: a named biocontainers file and both bare ones (.yaml, .json)
# bwa: a named and an untyped (older) bio.tools record side by side
CONTENT = {
    "data/bwa/bwa.biotools.json": json.dumps(BIOTOOLS_BWA),
    "data/bwa/bioconda_bwa.yaml": "package:\n  name: bwa\nabout:\n  summary: BWA from Bioconda\n",
    "data/bwa/bwa.biocontainers.yaml": "name: bwa\ndescription: BWA container\n",
    "data/bwa/bwa.oeb.metrics.json": json.dumps({"biotoolsID": "bwa"}),
    "data/bwa/bwa.json": json.dumps(
        {
            "biotoolsID": "bwa",
            "name": "BWA (old)",
            "description": "Old description",
            "topic": [
                {"term": "Genomics", "uri": "http://edamontology.org/topic_0622"}
            ],
            "publication": [{"doi": "10.1/z", "metadata": {"citationCount": 99}}],
        }
    ),
    "data/bwa/bwa.debian.yaml": (
        "package: bwa\ntopics:\n- Mapping\n- Sequence analysis\nedam_scopes:\n"
        "- name: summary\n  function:\n  - Read mapping\n  - Genome indexing\n"
        "  input:\n  - data: Sequence\n    formats: [FASTA]\n"
        "- name: index\n  function: Sequence alignment\n"
    ),
    "data/BLAST/biocontainers.yaml": (
        "softwares:\n  NCBI BLAST+:\n    software: NCBI BLAST+\n    labels:\n"
        "      about.summary: basic local alignment search tool\n"
        "      about.home: http://blast.ncbi.nlm.nih.gov\n"
        "      about.license: SPDX:MIT\n    versions: []\n"
    ),
    "data/HTSlib/biocontainers.yaml": (
        "softwares:\n"
        "  htslib-test:\n    software: htslib-test\n    labels:\n"
        "      about.summary: test data for HTSlib\n    versions: []\n"
        "  tabix:\n    software: tabix\n    labels:\n"
        "      about.summary: generic indexer for TAB-delimited files\n    versions: []\n"
    ),
    "data/odd/other.galaxy.json": json.dumps({"Suite_ID": "other"}),
    "data/p.r.e.s.s/p.r.e.s.s..json": json.dumps(
        {
            "biotoolsID": "P.R.E.S.S.",
            "name": "P.R.E.S.S.",
            "description": "Protein REsidue Surface Scanner",
            "topic": [
                {"term": "Proteins", "uri": "http://edamontology.org/topic_0078"}
            ],
            "publication": [
                {"doi": "10.1/P", "metadata": {"citationCount": 4}},
                {"doi": "10.1/p", "metadata": {"citationCount": 4}},
            ],
        }
    ),
    "data/nanosv/biocontainers.json": json.dumps(
        {
            "softwares": {
                "nanosv": {
                    "software": "nanosv",
                    "labels": {
                        "about.summary": "Structural variants in long reads",
                        "about.home": "https://github.com/mroosmalen/nanosv",
                        "about.license": "MIT",
                    },
                    "versions": [],
                }
            }
        }
    ),
    "data/notes/notes.json": json.dumps({"title": "notes"}),
    "data/imagej2/imagej2.galaxy.jsonld": json.dumps({"@graph": []}),
    "data/samtools/samtools.biocontainers.yaml": (
        "name: samtools\ndescription: Tools for SAM files\nlicense: MIT\n"
    ),
    "data/samtools/biocontainers.yaml": (
        "softwares:\n  samtools:\n    software: samtools-bare\n    labels:\n"
        "      about.summary: bare summary\n      about.home: http://www.htslib.org\n"
        "      about.license: SPDX:MIT\n    versions: []\n"
    ),
    "data/samtools/biocontainers.json": json.dumps(
        {
            "softwares": {
                "samtools": {
                    "software": "samtools-json",
                    "labels": {"about.home": "http://json.example.org"},
                    "versions": [],
                }
            }
        }
    ),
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


TOOL_IDS = [
    "BLAST",
    "HTSlib",
    "bioconda/10x_bamtofastq",
    "bioconductor/limma",
    "bwa",
    "debian/nodesc",
    "nanosv",
    "odd",
    "p.r.e.s.s",
    "samtools",
]


def test_read_tool_ids(snapshot: sh_rsec.RsecSnapshot) -> None:
    got = [t.tool_id for t in snapshot.tools]
    expect = TOOL_IDS
    assert got == expect


def test_read_drops_folder_without_record_files(
    snapshot: sh_rsec.RsecSnapshot,
) -> None:
    got = snapshot.dropped_folders
    expect = ["imagej2", "notes"]
    assert got == expect


@pytest.mark.parametrize("folder", ["bwa", "BLAST", "nanosv", "odd", "p.r.e.s.s"])
def test_not_read_drops_folder_with_records(
    snapshot: sh_rsec.RsecSnapshot, folder: str
) -> None:
    # bwa: the Atlas makes a tool of it; the others the Atlas drops
    got = folder in snapshot.dropped_folders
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
                ("data/bwa/bwa.debian.yaml", "debian", "bwa"),
                ("data/bwa/bwa.json", "biotools", "bwa"),
                ("imports/galaxy/bwa_suite.galaxy.json", "galaxy", "bwa_suite"),
            ],
        ),
        ("BLAST", [("data/BLAST/biocontainers.yaml", "biocontainers", "BLAST")]),
        ("odd", [("data/odd/other.galaxy.json", "galaxy", "other")]),
        ("p.r.e.s.s", [("data/p.r.e.s.s/p.r.e.s.s..json", "biotools", "p.r.e.s.s")]),
        (
            "nanosv",
            [("data/nanosv/biocontainers.json", "biocontainers", "nanosv")],
        ),
        (
            "samtools",
            [
                ("data/samtools/biocontainers.json", "biocontainers", "samtools"),
                ("data/samtools/biocontainers.yaml", "biocontainers", "samtools"),
                (
                    "data/samtools/samtools.biocontainers.yaml",
                    "biocontainers",
                    "samtools",
                ),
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
        "data/notes/notes.json",
        "data/imagej2/imagej2.galaxy.jsonld",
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
        (
            # only a bare biocontainers.yaml: its one softwares entry
            "BLAST",
            sh_rsec.Tool(
                tool_id="BLAST",
                name="NCBI BLAST+",
                description="basic local alignment search tool",
                homepage="http://blast.ncbi.nlm.nih.gov",
                licence="SPDX:MIT",
                biotools_id=None,
                citation_count=None,
            ),
        ),
        (
            # only an untyped bio.tools .json: columns, id and deduped citations
            "p.r.e.s.s",
            sh_rsec.Tool(
                tool_id="p.r.e.s.s",
                name="P.R.E.S.S.",
                description="Protein REsidue Surface Scanner",
                homepage=None,
                licence=None,
                biotools_id="P.R.E.S.S.",
                citation_count=4,
            ),
        ),
        (
            # only a bare biocontainers.json
            "nanosv",
            sh_rsec.Tool(
                tool_id="nanosv",
                name="nanosv",
                description="Structural variants in long reads",
                homepage="https://github.com/mroosmalen/nanosv",
                licence="MIT",
                biotools_id=None,
                citation_count=None,
            ),
        ),
        (
            # a bare file whose two entries are both not named like the folder
            "HTSlib",
            sh_rsec.Tool(
                tool_id="HTSlib",
                name="HTSlib",
                description=None,
                homepage=None,
                licence=None,
                biotools_id=None,
                citation_count=None,
            ),
        ),
        (
            # the named file wins; the bare .yaml, before the bare .json, fills the
            # homepage it lacks
            "samtools",
            sh_rsec.Tool(
                tool_id="samtools",
                name="samtools",
                description="Tools for SAM files",
                homepage="http://www.htslib.org",
                licence="MIT",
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
    # bwa: Debian repeats "Mapping", "Read mapping" (bio.tools, kept with its URI) and
    # "Sequence alignment" (Galaxy), and adds "Genome indexing" and "Sequence analysis";
    # the untyped bwa.json adds "Genomics"
    expect = [
        ("bioconda/10x_bamtofastq", "topic", "Sequencing", None),
        ("bwa", "operation", "Genome indexing", None),
        ("bwa", "operation", "Read mapping", "http://edamontology.org/operation_3198"),
        ("bwa", "operation", "Sequence alignment", None),
        ("bwa", "topic", "Genomics", "http://edamontology.org/topic_0622"),
        ("bwa", "topic", "Mapping", "http://edamontology.org/topic_0102"),
        ("bwa", "topic", "Sequence analysis", None),
        ("p.r.e.s.s", "topic", "Proteins", "http://edamontology.org/topic_0078"),
    ]
    assert got == expect


@pytest.mark.parametrize(
    ("publication", "expect"),
    [
        # same DOI, differing only in case and spacing: counted once
        (
            [
                {"doi": "10.1/ABC", "metadata": {"citationCount": 7}},
                {"doi": " 10.1/abc", "metadata": {"citationCount": 7}},
            ],
            7,
        ),
        # same PMID, one entry without a DOI: once, the larger count
        (
            [
                {"doi": "10.1/a", "pmid": "111", "metadata": {"citationCount": 3}},
                {"pmid": "111", "metadata": {"citationCount": 4}},
            ],
            4,
        ),
        # same PMCID (case aside)
        (
            [
                {"pmcid": "PMC9", "metadata": {"citationCount": 5}},
                {"doi": "10.1/b", "pmcid": "pmc9", "metadata": {"citationCount": 5}},
            ],
            5,
        ),
        # an entry without a count beside its duplicate
        (
            [
                {"doi": "10.1/d", "metadata": {"citationCount": 31}},
                {"doi": "10.1/d"},
            ],
            31,
        ),
        # joined through a third entry sharing an identifier with each
        (
            [
                {"doi": "10.1/c", "metadata": {"citationCount": 2}},
                {"pmcid": "PMC1", "metadata": {"citationCount": 2}},
                {"doi": "10.1/c", "pmcid": "PMC1", "metadata": {"citationCount": 2}},
            ],
            2,
        ),
    ],
)
def test_citations_counts_publication_once(
    publication: list[dict[str, object]], expect: int
) -> None:
    got = sh_rsec._citations({"publication": publication}, "x.biotools.json")
    assert got == expect


@pytest.mark.parametrize(
    ("publication", "expect"),
    [
        # different identifiers of each kind
        (
            [
                {"doi": "10.1/a", "pmid": "1", "metadata": {"citationCount": 3}},
                {"doi": "10.1/b", "pmid": "2", "metadata": {"citationCount": 4}},
                {"pmcid": "PMC1", "metadata": {"citationCount": 5}},
            ],
            12,
        ),
        # no identifier: each entry counts as it is
        (
            [
                {"metadata": {"citationCount": 6}},
                {"doi": "", "metadata": {"citationCount": 6}},
            ],
            12,
        ),
    ],
)
def test_not_citations_merges_distinct_publications(
    publication: list[dict[str, object]], expect: int
) -> None:
    got = sh_rsec._citations({"publication": publication}, "x.biotools.json")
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
        10,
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
    expect = (TOOL_IDS, True)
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
            {"data/p.r.e.s.s/p.r.e.s.s..json": "{}"}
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
            # an imports/ record that parses to nothing: no folder to name a tool
            CONTENT | {"imports/bioconda/bioconda_empty.yaml": "{}\n"},
            "refusing to drop it",
        ),
        (
            CONTENT | {"data/BLAST/biocontainers.yaml": "softwares: [blast]\n"},
            "softwares is not an object of objects",
        ),
        (
            CONTENT
            | {"data/bwa/bwa.debian.yaml": "package: bwa\nedam_scopes: [summary]\n"},
            "edam_scopes entry is not an object",
        ),
    ],
)
def test_read_raises_source_error(
    tmp_path: Path, files: dict[str, str], match: str
) -> None:
    root = _repo(tmp_path / "content", files)
    with pytest.raises(sh_base.SourceError, match=match):
        sh_rsec.read(content_dir=root)


def test_read_skips_unreadable_untyped_json(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    root = _repo(tmp_path / "content", CONTENT | {"data/junk/junk.json": "{"})
    with caplog.at_level(logging.WARNING, logger="shelley_db.sources.rsec"):
        snap = sh_rsec.read(content_dir=root)
    got = (
        "junk" in snap.dropped_folders,
        "skipping unreadable data/junk/junk.json" in caplog.text,
    )
    expect = (True, True)
    assert got == expect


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
