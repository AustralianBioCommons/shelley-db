# shelley-db schema

Status: design for review, schema version 1. The loader is `shelley_db/build.py`; embeddings (phase 5) are not built yet.

## 1. Purpose

A weekly GitHub Actions build writes one SQLite file, `shelley.db`. It is published as
a release asset with a SHA-256 checksum. The file is written with mode 0644. Package metadata (licence, contributors,
sources) is stored inside the file. It answers four
questions about bioinformatics tools:

1. What does a tool do?
2. Can I run it, where, and in which versions?
3. Which reference genomes and indexes exist for it?
4. Where did each record come from, and from which source version?

Readers are the `shelley` CLI (search, and "can I run this here?") and anyone with
SQLite. The build also commits plain-text exports to this repo so weekly diffs show
real changes.

## 2. Sources

Every source record lands in the database. Numbers are from samples
taken on 2026-12-17, RSEc content at commit `2c9eed5`.

| `name` | What is read | Unit, count | Licence |
|---|---|---|---|
| `rsec-content` | github.com/research-software-ecosystem/content, branch `master`, at one commit (`2c9eed5` when sampled) | merged tools, 48,549 | CC BY 4.0 |
| `rsec-atlas` | `backend/merge_data_files.py` of RSEc-Atlas at commit `0de4c108…`, vendored | 1 file | MIT |
| `galaxy-containers` | directory listing of `/cvmfs/singularity.galaxyproject.org/all` (names, size, mtime; never file contents) | entries, 129,665 | none stated (section 14) |
| `galaxy-refdata` | every file in `/cvmfs/data.galaxyproject.org/{managed,byhand}/location/`, plus each folder's `tool_data_table_conf.xml` for column names | data rows, 20,714 | none stated (section 14) |
| `eessi` | https://www.eessi.io/api_data/data/eessi_api_metadata_software.json | module versions, 3,453 | none stated (section 14) |

What the samples showed:

- **RSEc content.** 42,862 folders under `data/`, plus `imports/{bioconda,bioconductor,galaxy,debian-med,biii,workflowhub}`.
  A folder holds up to: `<id>.biotools.json` (35,581 folders), `<id>.biocontainers.yaml`
  (8,971), `bioconda_<pkg>.yaml` (1,857), `<id>.bioconductor.json` (2,598),
  `<id>.galaxy.json` (572), `*.debian.yaml` (357), and `.jsonld`, `.ttl`,
  `.oeb.metrics.json`, `.workflowhub.json` copies or extras. Cross-references found:
  Bioconda `extra.identifiers` (`biotools:bwa`, `usegalaxy-eu:bwa_mem`); Galaxy
  `bio.tool_ID` and `Suite_conda_package` (`seurat` → `r-seurat`); BioContainers
  `name` and `identifiers`; bio.tools `download[].url` (`https://anaconda.org/bioconda/bwa`);
  Debian `registries` (`bio.tools`, `conda:bioconda`).
- **RSEc merge.** The pinned script groups records with a union-find. Inputs: each
  `data/` folder (its bio.tools, Bioconda, Bioconductor, Galaxy, Debian records), and
  each `imports/` record of Bioconductor, Bioconda, Galaxy or Debian that no folder holds
  (12,154 such orphans). It merges along the cross-references above, refuses a merge
  that would put two records of one single-record source in a group, and keeps Galaxy
  "main requirement" links loose (`seurat` stays apart from `r-seurat`). A merged
  record's id is the `data/` folder name (`bwa`), else `<source>/<id>` of its preferred
  record (`bioconda/10x_bamtofastq`). Run on `2c9eed5` it gives 48,552 groups, of
  which 48,497 become tools: the script drops 55 folders holding none of the files
  it reads. 46 hold only a bare `biocontainers.yaml` (for example `BLAST`, `Aliscore`;
  the script reads only `<folder>.biocontainers.yaml`), 6 an untyped `<id>.json`
  (`bioplex_2.0`, `p.r.e.s.s`), `imagej2` a Galaxy JSON-LD and `.ttl`, and two
  HTML-escaped folders (`color-normalization-of-h&amp;e-stains`) one extension-less
  BioImage JSON-LD file each. We keep the 46 and the 6 as tools (section 3), giving
  48,549. 130 other `.json` files sit in `data/` folders: 129 are bio.tools records
  in an untyped `<folder>.json` (122 beside a named `<folder>.biotools.json`, often an
  older copy; 7 alone, the 6 above and `phylogeny.lirmm.fr`), and
  `nanosv/biocontainers.json` is a bare BioContainers record in JSON, same shape.
  871 folders hold a bare `biocontainers.yaml` (802 beside a named one); its shape is
  `softwares: {<name>: {software, labels: {about.summary, about.home, about.license,
  …}, versions}}`, not the named file's flat `name`, `description`, `home_url`,
  `license`. Debian records give EDAM labels without URIs in `topics` and
  `edam_scopes[].function` (71 of 1,873 Debian files). BioImage (biii) and
  WorkflowHub imports are not merge inputs.
- **Galaxy containers.** 129,665 entries, 13,960 names. 125,406 tags contain `--`; two
  contain it twice (`samtools:1.2--0--1`, `lofreq:broken---2.5.1--py38h1bd3507_2`).
  1,785 `mulled-v2-<hash>` names with 3,721 tags of the form `<hash>-<n>`; no
  `mulled-v1`. Five entries have no `:`: the directory `bin`, `bjoern.txt`,
  `archive-old-builds.py`, `remove-old-builds.py`, and the hidden `.cvmfscatalog`
  (CVMFS's own marker; skipped like every name starting with `.`).
- **Galaxy reference data.** 120 `.loc` files with 18,391 data rows; only 6,071 of
  those rows are in files that `tool_data_table_conf.xml` names. 104 XML entries map 89
  table names to files; three files serve two tables (`bowtie_indices.loc` is both
  `bowtie_indexes` and `tophat_indexes`); `gatk_annotations.txt` is named but missing.
  31 `.loc` files are named by no table (for example `microbial_data.loc`, 10,144 rows),
  so they have no column names. Lines whose field count differs from the XML column
  count: 26 (`maf_index.loc` has 5 fields for 4 columns).
- **EESSI.** 1,078 software names, 3,453 versions over three stacks (2023.06: 1,262,
  2025.06: 1,729, 2026.06: 462). The stack is only given as the `EESSI/<stack>` entry
  in `required_modules`. 34 module names occur in two stacks, so a module is keyed by
  (stack, module). 18,160 extensions in 701 versions (types `r` 11,505, `python` 3,768,
  `perl` 2,141, `component` 581, `julia`, `ruby`, `octave`); 9 versions list an
  identical extension twice. `license`, `categories`, `identifier` and `image` are
  always empty. GPU builds: 57 versions over 14 GPU architectures.
  `architectures_map` maps a host CPU to the build EESSI serves it per stack
  (`x86_64/amd/zen5` → `x86_64/amd/zen4` in 2023.06; `riscv64/generic` → none).

### Non-`.loc` files in the reference-data folders

Rule: every regular file in `location/` is loaded, except `tool_data_table_conf.xml`
(read for column names and copied to `data/`) and names starting with `.`. One rule, no
list to maintain. Files that no XML table names load with no column names.

| File | In or out | Note |
|---|---|---|
| `managed/location/builds.txt` (1,224 rows) | in | genome build names; not in XML |
| `managed/location/ucsc_build_sites.txt` (3 rows) | in | not in XML |
| `byhand/location/bwa_index.loc-pre-0.7.10` (201 rows) | in | old copy of `bwa_index.loc`; not in XML, so no column names |
| `byhand/location/gd.*.txt` (4 files, 828 rows) | in | Genome Diversity tool data; not in XML |
| `byhand/location/ncbi_fcs_gx_{config,divisions}.tsv` | in | named in XML |
| `*/location/tool_data_table_conf.xml` | out of the tables | read for column names, copied to `data/` |

## 3. Decisions

- **A tool row is one merged RSEc record.** All 48,549 of them, with or without a
  description, container or module. The grouping is RSEc's own (RSEc-Atlas's merge of
  bio.tools, Bioconda, Bioconductor, Galaxy and Debian records), not a link to another
  source. Container names and EESSI software do *not* become tool rows. They stay in
  `container` and `eessi_module` and are found by name (indexed). Why: those rows would
  have no description or EDAM terms (containers have only a name), so their embeddings
  would be of a bare name and pollute semantic search, and every reader of `tool` would
  need a "kind" special case.
- **No cross-source links in version 1.** The schema captures each source in full and
  does not join tools to containers, EESSI modules or reference data. Users join by
  name in plain SQL (section 8). What we learnt about linking, and a tested design for
  it, is in `docs/linking-notes.md`.
- **Lists go in child tables.** `tool_edam`, `rsec_record`, `eessi_arch`,
  `eessi_extension`, `refdata_field`. Plain SQL joins work in every SQLite; a delimited
  column needs string splitting and an escaping rule. Views may build delimited strings
  for display (`tool_search.operations`), but nothing is stored that way.
- **RSEc merge: vendor, do not run.** Copy `merge_data_files.py` unmodified into
  `shelley_db/_vendor/rsec_atlas_merge.py` with its MIT notice, commit and SHA-256
  (`74e00bf7…ff88f`). Phase 3 sets its `data_dir` and `imports_dir` and calls
  `scan_data_folders()`, `scan_imports()` and `link_records()` (RSEc-Atlas's name for
  its grouping step). It gets the groups and the per-record file paths in memory. Running it as is would mean
  a `content/` checkout next to `backend/`, `shutil.rmtree` of an output folder, about
  50,000 JSON files, and re-parsing output that has lost the file paths and keeps only
  the first element of some lists. Unmodified means an update is a file replacement and
  a diff. The tool-naming rule (folder name, else `<source>/<id>`) is ten lines of
  `main()` that phase 3 copies with a comment; the `rsec-atlas` source row pins it.
  The script needs PyYAML.
- **Keep what the Atlas rule drops, when we can read it.** A `data/` folder the rule
  drops still becomes a tool, `tool_id` = the folder name, if it holds a file that is
  an `rsec_record` row (today: the 46 with only a bare `biocontainers.yaml` and the 6
  with only an untyped bio.tools `.json`). Folder names never contain `/`, so they
  cannot collide with a `<source>/<id>` id. Folders holding no such file (JSON-LD) are
  reported, not loaded: 3 at `2c9eed5`. Every bare `biocontainers.yaml` or
  `biocontainers.json` is an `rsec_record` row of its folder's tool, and so is every
  other `.json` in a folder (not `*.oeb.metrics.json`) that is an object with a
  `biotoolsID` (type `biotools`, after the named file). Folders whose names differ only
  in case or `-`/`_` (`BLAST`, `blast`) stay separate tools (`docs/linking-notes.md`, "Twin folders"). Alternative: merge such
  twins into one tool; it lost because it is a link RSEc does not state, and a wrong
  merge hides a tool.
- **Package metadata in three tables, Frictionless names.** `meta` keys, `contributor`
  and `source` columns use Frictionless Data Package v2 property names where one
  exists (section 9). There is no sidecar file. Contributors are a tiny table, not
  `meta` keys, because one person can have several roles, which would otherwise be a
  list in one value.
- **No conda ordering.** Each container stores the raw tag, the parts either side of
  the first `--`, and a three-valued `is_release` computed from the version text alone.
  Sorting stays with the consumer; `modified_at` is a usable "newest build" proxy.
- **FTS reads a view.** `tool_fts` is an external-content FTS5 table over the
  `tool_search` view. No text is stored twice, `rebuild` works, `highlight()` works,
  and the same view defines the embedding input.
- **Embeddings in their own table.** `tool_embedding` keeps 37 MB of vectors out of
  `tool`, and the next build copies unchanged vectors by `input_sha256` with one
  `INSERT … SELECT` from last week's file.

## 4. Entities

```mermaid
erDiagram
    tool ||--o{ rsec_record : "merged from"
    tool ||--o{ tool_edam : "described by"
    tool ||--|| tool_embedding : "has"
    eessi_module ||--o{ eessi_arch : "built for"
    eessi_module ||--o{ eessi_extension : "bundles"
    eessi_arch_map }o..o{ eessi_arch : "host arch to build arch, by name"
    refdata_file ||--o{ refdata_table : "serves"
    refdata_file ||--o{ refdata_row : "holds"
    refdata_row ||--o{ refdata_field : "has"
```

Dotted lines are joins on names, not foreign keys. `meta`, `contributor`, `source` and
`container` (one flat table) stand alone. `tool_search` (view) and `tool_fts` (FTS5) sit on `tool` and `tool_edam`.
`tool`, `container`, the EESSI tables and the reference-data tables have no links
between them in version 1.

## 5. DDL

This is exactly the script that was run to test the examples in section 8
(SQLite 3.45.1, Python `sqlite3`). The loader ships it as `shelley_db/schema.sql`, and a
test checks that the file and the block below are identical.

```sql
-- shelley-db catalogue schema, version 1
PRAGMA user_version = 1;

-- Package facts: one row per key.
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
) WITHOUT ROWID;

-- People credited for the database: one row per person and role.
CREATE TABLE contributor (
    title TEXT NOT NULL,
    email TEXT,
    role  TEXT NOT NULL,
    PRIMARY KEY (title, role)
) WITHOUT ROWID;

-- One row per source read by this build.
-- Frictionless names: name, title, path, version, hash, bytes, license_name, license_path.
-- Our own: read_at, attribution, record_count, record_unit.
CREATE TABLE source (
    name         TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    path         TEXT NOT NULL,
    version      TEXT NOT NULL,
    hash         TEXT NOT NULL CHECK (hash LIKE 'sha256:%'),
    bytes        INTEGER NOT NULL,
    license_name TEXT,
    license_path TEXT,
    read_at      TEXT NOT NULL,
    attribution  TEXT,
    record_count INTEGER NOT NULL,
    record_unit  TEXT NOT NULL
) WITHOUT ROWID;

-- RSEc: one row per merged RSEc record.
CREATE TABLE tool (
    tool_rowid     INTEGER PRIMARY KEY,
    tool_id        TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    description    TEXT,
    homepage       TEXT,
    licence        TEXT,
    biotools_id    TEXT,
    citation_count INTEGER
);

-- RSEc: the content-repo files merged into each tool.
CREATE TABLE rsec_record (
    path        TEXT PRIMARY KEY,
    tool_id     TEXT NOT NULL REFERENCES tool (tool_id),
    record_type TEXT NOT NULL,
    record_id   TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX rsec_record_tool ON rsec_record (tool_id);

CREATE TABLE tool_edam (
    tool_id TEXT NOT NULL REFERENCES tool (tool_id),
    kind    TEXT NOT NULL CHECK (kind IN ('operation', 'topic')),
    term    TEXT NOT NULL,
    uri     TEXT,
    PRIMARY KEY (tool_id, kind, term)
) WITHOUT ROWID;

CREATE TABLE tool_embedding (
    tool_id      TEXT PRIMARY KEY REFERENCES tool (tool_id),
    input_sha256 TEXT NOT NULL,
    vector       BLOB NOT NULL CHECK (length(vector) = 768)
);

-- The text that is indexed and embedded, one row per tool.
CREATE VIEW tool_search AS
SELECT
    t.tool_rowid,
    t.name,
    t.tool_id,
    (SELECT group_concat(term, '; ') FROM (
        SELECT term FROM tool_edam e
        WHERE e.tool_id = t.tool_id AND e.kind = 'operation' ORDER BY term)
    ) AS operations,
    (SELECT group_concat(term, '; ') FROM (
        SELECT term FROM tool_edam e
        WHERE e.tool_id = t.tool_id AND e.kind = 'topic' ORDER BY term)
    ) AS topics,
    t.description
FROM tool t;

CREATE VIRTUAL TABLE tool_fts USING fts5 (
    name,
    tool_id,
    operations,
    topics,
    description,
    content = 'tool_search',
    content_rowid = 'tool_rowid',
    tokenize = 'porter unicode61'
);

-- Galaxy containers: one row per entry in /cvmfs/singularity.galaxyproject.org/all.
CREATE TABLE container (
    file_name   TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    tag         TEXT,
    version     TEXT,
    build       TEXT,
    is_release  INTEGER CHECK (is_release IN (0, 1)),
    kind        TEXT NOT NULL CHECK (kind IN ('package', 'mulled', 'other')),
    size_bytes  INTEGER,
    modified_at TEXT
) WITHOUT ROWID;
CREATE INDEX container_name ON container (name);

-- EESSI: one row per module version.
CREATE TABLE eessi_module (
    module_id         INTEGER PRIMARY KEY,
    stack             TEXT NOT NULL,
    module            TEXT NOT NULL,
    software          TEXT NOT NULL,
    version           TEXT NOT NULL,
    version_suffix    TEXT NOT NULL,
    toolchain         TEXT NOT NULL,
    toolchain_version TEXT NOT NULL,
    homepage          TEXT,
    description       TEXT,
    UNIQUE (stack, module)
);
CREATE INDEX eessi_module_software ON eessi_module (software);

CREATE TABLE eessi_arch (
    module_id INTEGER NOT NULL REFERENCES eessi_module (module_id),
    cpu_arch  TEXT NOT NULL,
    gpu_arch  TEXT NOT NULL,
    PRIMARY KEY (module_id, cpu_arch, gpu_arch)
) WITHOUT ROWID;
CREATE INDEX eessi_arch_cpu ON eessi_arch (cpu_arch);

CREATE TABLE eessi_arch_map (
    stack      TEXT NOT NULL,
    host_arch  TEXT NOT NULL,
    eessi_arch TEXT NOT NULL,
    PRIMARY KEY (stack, host_arch)
) WITHOUT ROWID;

CREATE TABLE eessi_extension (
    module_id INTEGER NOT NULL REFERENCES eessi_module (module_id),
    position  INTEGER NOT NULL,
    type      TEXT NOT NULL,
    name      TEXT NOT NULL,
    version   TEXT NOT NULL,
    PRIMARY KEY (module_id, position)
) WITHOUT ROWID;
CREATE INDEX eessi_extension_name ON eessi_extension (name);

-- Galaxy reference data: files under /cvmfs/data.galaxyproject.org/{managed,byhand}/location/.
CREATE TABLE refdata_file (
    file_id   INTEGER PRIMARY KEY,
    path      TEXT NOT NULL UNIQUE,
    sha256    TEXT NOT NULL,
    row_count INTEGER NOT NULL
);

CREATE TABLE refdata_table (
    table_name TEXT NOT NULL,
    file_id    INTEGER NOT NULL REFERENCES refdata_file (file_id),
    PRIMARY KEY (table_name, file_id)
) WITHOUT ROWID;

CREATE TABLE refdata_row (
    row_id  INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES refdata_file (file_id),
    line_no INTEGER NOT NULL,
    value   TEXT,
    dbkey   TEXT,
    name    TEXT,
    path    TEXT,
    UNIQUE (file_id, line_no)
);
CREATE INDEX refdata_row_dbkey ON refdata_row (dbkey);

CREATE TABLE refdata_field (
    row_id      INTEGER NOT NULL REFERENCES refdata_row (row_id),
    position    INTEGER NOT NULL,
    column_name TEXT,
    value       TEXT NOT NULL,
    PRIMARY KEY (row_id, position)
) WITHOUT ROWID;
```

## 6. Columns

Dates are ISO 8601 UTC text (`2026-12-17T08:30:55Z`). NULL means "the source gave no
value". Every text column holds source text unchanged unless the row says otherwise.

In this section and section 9, **F** marks a Frictionless Data Package v2 property
name; **ours** marks a field Frictionless has no property for.

### meta

| Column | Meaning |
|---|---|
| `key` | Name of the fact. |
| `value` | Its value as text. |

A key with no value is left out, not stored as NULL (`value` is NOT NULL): `build_run_url`
outside GitHub Actions, `generator_commit` when neither `GITHUB_SHA` nor git gives one,
and the `embedding_*` keys until the embedding step runs (phase 5).

| Key | Kind | Value |
|---|---|---|
| `name` | F | `shelley-db` |
| `title` | F | `shelley-db catalogue of bioinformatics tools` |
| `version` | F | Build id: `YYYY-MM-DD`, suffix `.2` for a same-day rebuild. Also the release tag. |
| `created` | F | When the build finished writing the file. |
| `license_name` | F (`licenses[].name`) | `CC-BY-4.0` |
| `license_path` | F (`licenses[].path`) | `https://creativecommons.org/licenses/by/4.0/` |
| `schema_version` | ours | Same as `PRAGMA user_version`. |
| `build_started_at` | ours | When the build started. |
| `build_run_url` | ours | The GitHub Actions run. |
| `generator` | ours | `shelley-db <version>`. |
| `generator_commit` | ours | Git commit of this repo that built the file. |
| `embedding_model` | ours | `BAAI/bge-small-en-v1.5` |
| `embedding_dim` | ours | `384` |
| `embedding_dtype` | ours | `float16`, little-endian, L2-normalised before conversion. |

### contributor

Frictionless `contributors`, with its list of `roles` stored one role per row.

| Column | Kind | Meaning |
|---|---|---|
| `title` | F | Person's name. |
| `email` | F | Contact address. |
| `role` | F (`roles[]`) | `creator` or `contact`. |

Rows today: `Frederick Jaya | frederick.jaya@sydney.edu.au | creator` and
`Frederick Jaya | frederick.jaya@sydney.edu.au | contact`.

### source

| Column | Kind | Meaning |
|---|---|---|
| `name` | F | Short id, one of the five in section 2. |
| `title` | F | Human name, e.g. "Galaxy BioContainers (Singularity) on CVMFS". |
| `path` | F | Where it was read: repo URL, CVMFS path or download URL. |
| `version` | F | RSEc and RSEc-Atlas: git commit. CVMFS: repository revision (`getfattr -n user.revision`, e.g. `14438`). EESSI: the file's `timestamp` field. |
| `hash` | F | `sha256:<hex>` of what was read. EESSI: the downloaded bytes. Containers: the committed listing `data/sources/galaxy-containers.tsv`. Reference data: the `sha256sum`-format manifest of all files read, sorted by path. RSEc content: the output of `git ls-tree -r HEAD data imports`, which lists every blob id. RSEc-Atlas: the script file. |
| `bytes` | F | Size of the same bytes that `hash` covers. |
| `license_name` | F (`licenses[].name`) | SPDX id (`CC-BY-4.0`, `MIT`); NULL when the upstream states none (Galaxy containers, Galaxy reference data, EESSI). |
| `license_path` | F (`licenses[].path`) | Licence URL; NULL when unknown. |
| `read_at` | ours | When the build finished reading it. |
| `attribution` | ours | Credit line to show with derived content, e.g. "Research Software Ecosystem content, CC BY 4.0, https://github.com/research-software-ecosystem/content". |
| `record_count` | ours | Rows loaded from it. |
| `record_unit` | ours | What `record_count` counts: `merged tools`, `entries`, `data rows`, `module versions`, `files`. |

### tool

| Column | Meaning |
|---|---|
| `tool_rowid` | Stable integer key for FTS (`tool_fts.rowid`). Not stable across builds. |
| `tool_id` | The merged record's id from the RSEc-Atlas rule: `bwa`, `bioconda/10x_bamtofastq`. Stable across builds while RSEc keeps the folder. |
| `name` | Display name from the first record that has one, in this order: bio.tools (`<folder>.biotools.json`, then an untyped bio.tools `.json`), Bioconductor, Bioconda, Galaxy, BioContainers (`<folder>.biocontainers.yaml`, then the bare `biocontainers.yaml`, then the bare `biocontainers.json`), Debian. Falls back to `tool_id`. |
| `description` | Same order: bio.tools `description`, Bioconductor `Title`, Bioconda `about.summary`, Galaxy `Description`, BioContainers `description` (bare file: `labels.about.summary`), Debian `description`. From a bare file, only the `softwares` entry named like the folder (exactly, else the one case-insensitive match), else the only entry, is read; with several entries and no match (`HTSlib`: `htslib-test`, `tabix`) none is. |
| `homepage` | Same order. |
| `licence` | Same order, as written in the record (bio.tools gives none for about half). |
| `biotools_id` | bio.tools id when the tool has a bio.tools record (the named file's when it has two). |
| `citation_count` | Sum of `publication[].metadata.citationCount` in the bio.tools record (the named file when there are two), each publication once; NULL without a bio.tools record. Entries sharing a DOI (case-insensitive, trimmed), PMID or PMCID are one publication, counted with their largest count; entries with no identifier count as they are. Left out of the text export because it changes weekly. **Caveat:** these are bio.tools' counts, sourced from Europe PMC, which the bio.tools maintainer considers very inaccurate. Use them for rough ranking only. |

### rsec_record

One row per RSEc file used for the tool. Gives the cross-references and the CC BY 4.0
attribution: `source.path || '/blob/' || source.version || '/' || path` is the file's URL.

| Column | Meaning |
|---|---|
| `path` | Path in the content repo, e.g. `data/bwa/bioconda_bwa.yaml`, `imports/galaxy/10x_bamtofastq.galaxy.json`. |
| `tool_id` | The tool it was merged into. |
| `record_type` | `biotools`, `bioconda`, `biocontainers`, `bioconductor`, `galaxy` or `debian`. `biocontainers` covers `<folder>.biocontainers.yaml` and the bare `biocontainers.yaml` and `biocontainers.json`; `biotools` covers `<folder>.biotools.json` and untyped bio.tools `.json` files (`bioplex_2.0.json`). `record_id` is the folder for all four. |
| `record_id` | Id within that type: bio.tools id, Bioconda package, Galaxy `Suite_ID`, … |

### tool_edam

| Column | Meaning |
|---|---|
| `tool_id` | The tool. |
| `kind` | `operation` or `topic`. |
| `term` | EDAM label, e.g. `Sequence alignment`. From bio.tools (`function[].operation[]`, `topic[]`; both files when a folder has two), Galaxy (`EDAM_operations`, `EDAM_topics`) and Debian (`edam_scopes[].function` as operations, `topics`). Duplicates across a tool's records are kept once, the bio.tools one first, so its URI is kept. Debian labels are not checked against EDAM and include typos (`Sequence trimmimg`). |
| `uri` | EDAM URI when a record gives one (bio.tools does; Galaxy and Debian give labels only). |

### tool_embedding

| Column | Meaning |
|---|---|
| `tool_id` | The tool. Every tool has one row. |
| `input_sha256` | SHA-256 (hex) of `embedding_model + "\n" + text`, where text is `"{name} ({tool_id}): {description} \| Operations: {operations} \| Topics: {topics}"` from `tool_search`, NULLs as empty strings. Same hash next week means reuse the vector. |
| `vector` | 384 float16 values, little-endian, 768 bytes. |

### tool_search (view) and tool_fts

`tool_search` gives per tool: `tool_rowid`, `name`, `tool_id`, `operations` and
`topics` (terms sorted, joined with `; `), `description`. `tool_fts` indexes those five
columns, in that order, with the `porter unicode61` tokenizer. Column order matches
shelley's current five BM25 weights.

### container

| Column | Meaning |
|---|---|
| `file_name` | Entry name as listed, e.g. `bwa:0.7.18--he4a0461_0`. |
| `name` | Text before the first `:`; whole entry when there is no `:`. |
| `tag` | Text after the first `:`; NULL when none. |
| `version` | Tag before its first `--`; the whole tag when it has no `--` (mulled tags, `ambertools:20.4`). |
| `build` | Tag after its first `--`; NULL when none. `samtools:1.2--0--1` gives `1.2` and `0--1`. |
| `is_release` | 1 when `version` is dotted digits (`^v?[0-9]+(\.[0-9]+)*$`). 0 when it is `latest`, a 7–40 character hex hash with a letter, or contains `dev`, `rc`, `alpha`, `beta`, `pre` or `snapshot` not preceded by a letter. NULL otherwise, and always for `mulled` and `other`. Today: 122,801 ones, 654 zeros, 6,210 NULLs. |
| `kind` | `package` (tagged, not mulled), `mulled` (`mulled-v1-`/`mulled-v2-` names), `other` (no tag: scripts, a text file, a directory). |
| `size_bytes` | From `stat`; NULL for directories. |
| `modified_at` | From `stat` (mtime). |

### eessi_module

| Column | Meaning |
|---|---|
| `module_id` | Integer key, not stable across builds. |
| `stack` | EESSI release, from `required_modules` entry `EESSI/<stack>`, e.g. `2023.06`. |
| `module` | `module.full_module_name`, what you `module load`: `BWA/0.7.18-GCCcore-12.3.0`. |
| `software` | Software name (the JSON key), equal to `module.module_name`: `BWA`. |
| `version`, `version_suffix` | `version`, `versionsuffix` (`''` when none, e.g. `-CUDA-12.4.0`). |
| `toolchain`, `toolchain_version` | `toolchain.name`, `toolchain.version` (`GCCcore`, `12.3.0`; `system` for none). |
| `homepage`, `description` | Per version, as given (45 software names have differing descriptions across versions). |

Not stored: `required_modules` other than the stack, `toolchain_families_compatibility`,
and the four always-empty fields. The committed JSON copy keeps them.

### eessi_arch

One row per CPU architecture of a module; for GPU builds, one row per (CPU, GPU) pair
instead.

| Column | Meaning |
|---|---|
| `module_id` | The module. |
| `cpu_arch` | e.g. `x86_64/amd/zen3`. |
| `gpu_arch` | e.g. `nvidia/cc80`; `''` for a CPU-only build on that CPU. |

### eessi_arch_map

| Column | Meaning |
|---|---|
| `stack` | EESSI release. |
| `host_arch` | The machine's CPU as EESSI names it. |
| `eessi_arch` | The build EESSI uses on it; `''` when the stack has none. |

### eessi_extension

| Column | Meaning |
|---|---|
| `module_id` | The module that bundles it (e.g. `R-bundle-Bioconductor/3.18-foss-2023a-R-4.3.2`). |
| `position` | Index in the source list; keeps the 9 exact duplicates. |
| `type` | `r`, `python`, `perl`, `component`, `julia`, `ruby`, `octave`. |
| `name`, `version` | As given: `Seurat`, `5.0.1`. |

### refdata_file

| Column | Meaning |
|---|---|
| `file_id` | Integer key. |
| `path` | Relative to `/cvmfs/data.galaxyproject.org/`: `byhand/location/bwa_index.loc`. |
| `sha256` | Of the file's bytes. |
| `row_count` | Data rows loaded (not blank, not starting with `#`). |

### refdata_table

One row per (table, file) pair in a `tool_data_table_conf.xml`, for files that exist.

| Column | Meaning |
|---|---|
| `table_name` | Galaxy data table: `bwa_indexes`, `all_fasta`. |
| `file_id` | A file that feeds it. |

### refdata_row

| Column | Meaning |
|---|---|
| `row_id` | Integer key. |
| `file_id`, `line_no` | Where the row is (1-based line in the file). |
| `value`, `dbkey`, `name`, `path` | Copies of the fields whose XML column has that name; NULL when the file has no such column or no XML entry. `path` points into CVMFS and is never read. |

### refdata_field

Every tab-separated field of every row, so nothing is lost.

| Column | Meaning |
|---|---|
| `row_id`, `position` | Row and 0-based field index. |
| `column_name` | XML column name; NULL when the file has none or the row has extra fields. If two tables name one file with different columns, the loader stops (today they agree). |
| `value` | The field text. |

## 7. Row counts and size

Counts are from the real build of 2026-12-18 (RSEc content `2c9eed5`), without
embeddings; `tool_embedding` is empty until phase 5 and then has one row per tool.

| Table | Rows |
|---|---|
| `tool` | 48,549 (`tool_embedding`: 0 now, 48,549 after phase 5) |
| `rsec_record` | 63,095 (872 bare BioContainers files, one of them `.json`; 129 untyped bio.tools `.json`) |
| `tool_edam` | 195,517 (95 from Debian only) |
| `container` | 129,881 |
| `eessi_module` / `eessi_arch` / `eessi_arch_map` / `eessi_extension` | 3,453 / 54,629 / 54 / 18,160 |
| `refdata_file` / `refdata_table` / `refdata_row` / `refdata_field` | 129 / 103 / 20,714 / 107,982 |
| `contributor` | 2 |

Size, measured: 92.4 MB raw, 23.2 MB gzipped, without vectors. Estimate for phase 5, from
a scratch fill with random vectors: about 137 MB raw, about 62 MB gzipped with them.
Vectors are 50 MB of that and barely compress. Largest others: `container` 17 MB plus 7 MB index, `tool` 14 MB, `tool_edam`
12 MB, FTS 8 MB.

## 8. Example queries

All were run against the test rows. Parameters are written inline.

### What does a tool do?

```sql
SELECT t.tool_id, t.name, t.description, t.homepage, t.licence,
       s.operations, s.topics
FROM tool t JOIN tool_search s USING (tool_rowid)
WHERE t.tool_id = 'bwa';
```

One row: `bwa | BWA | Fast, accurate, memory-efficient aligner … | http://bio-bwa.sourceforge.net | MIT | Genome indexing; Read mapping; Sequence alignment | Mapping`.

### Can I run it, where, in which versions?

There are no links in version 1, so the user (or shelley) joins by name. Containers
of the `bwa` package, newest build first:

```sql
SELECT c.file_name, c.version, c.build, c.is_release, c.size_bytes
FROM container c
WHERE c.name = 'bwa'
ORDER BY c.modified_at DESC;
```

Rows like `bwa:0.7.19--h577a1d6_1 | 0.7.19 | h577a1d6_1 | 1 | 25837568`.

The tool `seurat` has no container of its own name; its containers are packaged as
`r-seurat`. A name search finds them:

```sql
SELECT c.name, count(*) AS tags, max(c.modified_at) AS newest
FROM container c
WHERE c.name LIKE '%seurat%'
GROUP BY c.name
ORDER BY c.name;
```

Rows like `r-seurat | 14 | …` and `seurat-scripts | 11 | …` (today's counts).

Containers named like any of a tool's own RSEc records (its Bioconda and BioContainers
package names, bio.tools id, …):

```sql
SELECT c.file_name, group_concat(DISTINCT r.record_type) AS named_by
FROM rsec_record r JOIN container c ON c.name = r.record_id
WHERE r.tool_id = 'bwa'
GROUP BY c.file_name
ORDER BY c.file_name;
```

Rows like `bwa:0.7.18--he4a0461_0 | biotools,bioconda,biocontainers`.

EESSI modules with toolchain and architectures:

```sql
SELECT m.stack, m.module, m.toolchain || '/' || m.toolchain_version AS toolchain,
       group_concat(DISTINCT a.cpu_arch) AS cpu_archs,
       group_concat(DISTINCT nullif(a.gpu_arch, '')) AS gpu_archs
FROM eessi_module m JOIN eessi_arch a USING (module_id)
WHERE lower(m.software) = 'bwa'
GROUP BY m.module_id
ORDER BY m.stack, m.module;
```

Rows like `2023.06 | BWA/0.7.18-GCCcore-12.3.0 | GCCcore/12.3.0 | x86_64/amd/zen3,… | NULL`.

"Can I run it on this machine?" for host CPU `x86_64/amd/zen5` and no GPU:

```sql
SELECT m.stack, m.module, a.cpu_arch AS build_used
FROM eessi_module m
JOIN eessi_arch_map am ON am.stack = m.stack AND am.host_arch = 'x86_64/amd/zen5'
JOIN eessi_arch a ON a.module_id = m.module_id AND a.cpu_arch = am.eessi_arch
                 AND a.gpu_arch = ''
WHERE lower(m.software) = 'bwa';
```

One row per runnable module: `2023.06 | BWA/0.7.18-GCCcore-12.3.0 | x86_64/amd/zen4`.

EESSI extensions with a given name:

```sql
SELECT x.type, x.name, x.version, m.stack, m.module
FROM eessi_extension x JOIN eessi_module m USING (module_id)
WHERE lower(x.name) = 'seurat'
ORDER BY m.stack, m.module;
```

`r | Seurat | 5.0.1 | 2023.06 | R-bundle-Bioconductor/3.18-foss-2023a-R-4.3.2`.

### Which reference data exists for it?

Data tables whose name starts with the tool's name, then their rows:

```sql
SELECT DISTINCT table_name FROM refdata_table WHERE table_name LIKE 'bwa%'
ORDER BY table_name;
SELECT rt.table_name, r.dbkey, r.name, r.path, f.path AS loc_file, r.line_no
FROM refdata_table rt
JOIN refdata_row r ON r.file_id = rt.file_id
JOIN refdata_file f ON f.file_id = r.file_id
WHERE rt.table_name = 'bwa_indexes'
ORDER BY r.dbkey;
```

First query: `bwa_indexes`, `bwa_indexes_color`, `bwa_mem2_indexes`, `bwa_mem_indexes`
(today). Second: rows like `bwa_indexes | Araly1 | Arabidopsis lyrata: Araly1 |
/cvmfs/…/Araly1/bwa_index/Araly1.fa | byhand/location/bwa_index.loc | 40`.

### Where did a record come from, and from which source version?

```sql
SELECT name, title, path, version, hash, bytes, read_at, record_count, record_unit
FROM source ORDER BY name;
```

One row per source, e.g. `rsec-content | … | https://github.com/research-software-ecosystem/content | 2c9eed5… | sha256:… | … | 48549 | merged tools`.

Attribution for a tool's text (CC BY 4.0):

```sql
SELECT r.record_type, s.path || '/blob/' || s.version || '/' || r.path AS url,
       s.license_name, s.attribution
FROM rsec_record r JOIN source s ON s.name = 'rsec-content'
WHERE r.tool_id = 'bwa' ORDER BY r.path;
```

### Full-text search

```sql
SELECT t.tool_id, t.name, bm25(tool_fts, 10.0, 3.0, 4.5, 3.5, 2.0) AS score
FROM tool_fts JOIN tool t ON t.tool_rowid = tool_fts.rowid
WHERE tool_fts MATCH 'single cell'
ORDER BY score
LIMIT 20;
```

Rows like `seurat | Seurat | -2.7`. BM25 scores are negative; lower is better.

### Read a tool's vector

```sql
SELECT vector, input_sha256 FROM tool_embedding WHERE tool_id = 'bwa';
```

```python
import numpy as np

vec = np.frombuffer(blob, dtype="<f2").astype(np.float32)  # shape (384,), norm about 1
all_rows = con.execute(
    "SELECT t.tool_rowid, e.vector FROM tool_embedding e "
    "JOIN tool t USING (tool_id) ORDER BY t.tool_rowid"
).fetchall()
matrix = np.frombuffer(b"".join(r[1] for r in all_rows), dtype="<f2").reshape(-1, 384)
```

## 9. Package metadata

There is no sidecar metadata file. The release carries `shelley.db` and
`shelley.db.sha256`; everything about the package lives in three tables: `meta`
(package facts and build facts), `contributor` (people and roles) and `source` (one row
per input). Their names follow Frictionless Data Package v2 where it has a property
(marked F in section 6): package `name`, `title`, `version`, `created`, `licenses[]`
(`license_name`, `license_path`) and `contributors[]` (`title`, `email`, `roles`); per
source `name`, `title`, `path`, `version`, `hash` (`sha256:<hex>`), `bytes` and
`licenses[]`. Fields Frictionless lacks keep plain names (`read_at`, `record_count`,
`record_unit`, `attribution`, `build_*`, `generator*`, `embedding_*`,
`schema_version`). If a `datapackage.json` is ever wanted, it can be generated from
these tables with a short query; the build does not produce or need one.

## 10. Text exports and `data/` layout

All files are UTF-8, LF line ends, tab-separated, with one header line. NULL is
written as an empty field. Tabs, CR and LF inside values become a single space. Rows
are sorted by all columns left to right, comparing code points (the same as bytewise
UTF-8 and `LC_ALL=C sort`). Sorting by every column makes the order total.

```
data/
  export/
    tools.tsv          one line per tool
    containers.tsv     one line per container entry
    sources.tsv        the source table
  sources/
    galaxy-containers.tsv
    galaxy-refdata/managed/location/<every file, verbatim>
    galaxy-refdata/byhand/location/<every file, verbatim>
    eessi/eessi_api_metadata_software.json
```

Export columns:

| File | Columns |
|---|---|
| `tools.tsv` | `tool_id`, `name`, `licence`, `homepage`, `biotools_id`, `operations`, `topics`, `description` (operations and topics as in `tool_search`; no `citation_count`, which moves weekly) |
| `containers.tsv` | `file_name`, `name`, `tag`, `version`, `build`, `is_release`, `kind` |
| `sources.tsv` | all `source` columns |

Example lines:

```
bwa	BWA	MIT	http://bio-bwa.sourceforge.net	bwa	Genome indexing; Read mapping; Sequence alignment	Mapping	Fast, accurate, memory-efficient aligner for short and long sequencing reads
bwa:0.7.18--he4a0461_0	bwa	0.7.18--he4a0461_0	0.7.18	he4a0461_0	1	package
```

Source copies (only the sources that change in place; RSEc is pinned by commit, not
copied):

- `galaxy-containers.tsv`: columns `entry`, `type` (`f` file, `d` directory), `size_bytes`,
  `modified_at`; sorted by `entry`. About 8.8 MB. Its SHA-256 is in `source.hash`.
- `galaxy-refdata/…`: every file of both `location/` folders, byte for byte, including
  both `tool_data_table_conf.xml`. Verbatim, not sorted, because the files are already
  plain text in their maintainers' order and `refdata_row.line_no` points into them.
  About 3.3 MB.
- `eessi/eessi_api_metadata_software.json`: the download re-written with sorted keys,
  one-space indent, and lists in source order (list order is data, e.g. extensions).
  About 16.6 MB; the `timestamp` line changes every week.

## 11. Schema versioning

- `PRAGMA user_version` and `meta.schema_version` hold the same integer, now 1.
- Bump it when a change can break a reader: a table or column removed or renamed, a
  type or meaning changed. Readers refuse a version they do not know.
- Adding a table, a nullable column, an index or a `meta` key does not bump it. Readers must ignore what they do not know.
- `meta.version` identifies the build; the release tag is the same string.

## 12. What shelley's search must change

Against `shelley/search/sqlite_source.py` and `embeddings.py`:

- Table `tools` becomes `tool`; `index_meta` becomes `meta` with new keys. Check
  `PRAGMA user_version` on open.
- `cvmfs_id` is gone, and version 1 has no tool-to-container links. shelley finds a
  tool's containers by name itself (section 8: `container.name` equal to the tool id
  or to one of its `rsec_record.record_id` values). `lookup_tool` searches `tool_id`,
  `biotools_id` and `lower(name)`; container names are a separate lookup on
  `container.name`.
- The table grows from 3,055 rows (tools with a container) to about 48,500 (all of
  RSEc). Search must filter or rank by availability, worked out by name as above, or
  users will see tools they cannot run.
- `tools_fts(name, cvmfs_id, edam_operations, edam_topics, description)` becomes
  `tool_fts(name, tool_id, operations, topics, description)`. Same arity, so the BM25
  weight tuple keeps its shape, but column 2 is now `tool_id`. Join on
  `tool.tool_rowid = tool_fts.rowid`.
- `edam_operations`/`edam_topics` text columns: read `tool_search` or `tool_edam`.
  `edam_inputs`/`edam_outputs` are dropped.
- `version_count` becomes a count of container entries found by name (and/or EESSI modules);
  `latest_mtime` becomes `max(container.modified_at)`. Both are queries, not columns.
- `citation_count` stays, NULL without bio.tools (treat as 0). Now each publication is
  counted once, and the counts are rough (section 6): rank by them, don't show them as
  exact.
- Embeddings move to `tool_embedding.vector`, read in `tool_rowid` order with a join.
  Model, dimension and dtype are unchanged.
- `SELECT_TOOLS_BY_ROWID_SQL` keeps working with `tool_rowid`. `suggest()` reads
  `tool_id` instead of `cvmfs_id`.
- The database is downloaded from the release instead of shipped inside the package.

## 13. Future work

Cross-source linking (tools to containers, EESSI modules and extensions, and reference
data) is deferred. `docs/linking-notes.md` records the methods tried, their counts,
known wrong and ambiguous cases, and a tested `link` table and `unmatched` view to
start from. They only read the tables above, so adding them later changes no capture
table.

## 14. Open questions and TODO

1. **TODO: ask for explicit licences.** None of the Galaxy container listing, the Galaxy
   reference data or the EESSI metadata states a licence, so `source.license_name` and
   `license_path` are NULL and `data/sources/NOTICE.md` says so. Ask the Galaxy Project
   and EESSI to state one. EESSI `description` text derives from EasyBuild easyconfigs
   (GPL-2.0). The database itself is CC BY 4.0, which covers this project's compilation
   only.
