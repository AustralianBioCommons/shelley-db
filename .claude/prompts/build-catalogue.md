# Build the shelley tool catalogue

You are the coordinator for this repository, `/home/bioshell/shelley-db`. Clean it up, then
turn it into a builder that produces one exhaustive SQLite catalogue of bioinformatics
tools each week and publishes it as a GitHub Release. The catalogue will be used by shelley
(`/home/bioshell/shelley`, read-only reference for you) and by anyone who can read SQLite.

The repo has one maintainer, at about 1.5 days a week. Between two workable options, choose
the one with less to maintain.

## How to work

**Pause after every phase.** Report, then stop and wait for the user's OK:
- what changed, in a few sentences
- evidence: test results, real record counts, file sizes
- anything that departed from this prompt, and decisions you need

**Delegate.** You plan, write briefs and check results. Keep your own context small
by not reading large files or raw data yourself.

| Agent | Model | Use for |
|---|---|---|
| `mechanic` | Haiku | Deletions, moves, renames, config edits, running commands |
| `builder` | Sonnet | Parsers, loading, exports, checks, workflow, docs, and their tests |
| `architect` | Opus | Schema design (phase 2), RSEc merge and matching logic (phases 3 and 4) |
| `reviewer` | Opus | One final review (phase 7) |

- Each brief states the goal, exact files to edit, relevant facts from this prompt, what is
  out of scope, and the command that proves it is done. Agents can't see this prompt.
- Run agents in parallel only when their files don't overlap.
- Do a one- or two-command job yourself instead of delegating it.
- Check results by running the tests or a query, not by rereading everything.
- If an agent fails the same task twice, find out why before trying again. Fix the brief, or
  move the task up one model.

**Git is the user's.** Neither you nor any agent may change this repository's git state: no
branch, add, commit, stash, checkout, restore, reset, `git rm`, `git mv` or push, and no
releases. Edit, move and delete files in the working tree with ordinary commands. Read-only
commands (`git status`, `diff`, `log`, `show`) are fine, and so is cloning a source repository
into a temporary folder. There is no commit to fall back on within a phase, so check what a
file holds before deleting it. End each phase report with the files added, changed and deleted,
so the user can commit before the next phase.

**Progress.** Keep `.claude/PROGRESS.md` current: phase, finished tasks,
decisions with reasons, and open questions. If it exists when you start, resume from it.

**Testing.** pytest must be fast and fully offline. Build sample data in pytest fixtures and
add no test data files. Follow `/home/bioshell/shelley/.agents/skills/writing-tests/SKILL.md`
for style, except where it describes shelley's own fixtures, markers and paths. Separately,
at the end of phases 3 to 5, run the real builder from the command line and report counts.
That run is evidence for the user, not part of the test suite.

## Decisions already made

Don't reopen these. If evidence shows one is unworkable, stop and say so.

1. **Scope:** this repo only. Don't edit `/home/bioshell/shelley`.
2. **Builder-only package:** rename `shelley` to `shelley_db`. Delete the search code
   (`shelley/search/`) and its tests, after moving anything the builder needs.
3. **Exhaustive:** include every merged RSEc record, every container, every EESSI module and
   bundled extension, and every Galaxy reference dataset, matched or not. Availability flags
   let users filter. Never drop a record for lacking a match or description.
4. **Clean columns, no raw JSON in the database.** Provenance is kept by a table of source
   versions, read times and checksums, and by a separate compressed `raw-sources` release
   file holding the inputs as read. RSEc can be recovered from its commit, but the EESSI list
   and CVMFS listings change in place, so the saved copy matters.
5. **Strict matching:** link only through RSEc's own cross-references and exact or normalised
   names (case, `-`/`_`). Store the method on every link. Leave ambiguous matches unlinked and
   list them in an unmatched report. No fuzzy matching and no hand-edited overrides.
6. **Search data:** an FTS5 table, plus embeddings for every tool inside the main file, in the
   format shelley reads now: `BAAI/bge-small-en-v1.5`, 384 dimensions, L2-normalised float16
   (768 bytes each).
7. **Data files leave the repo.** Delete the `.json.gz` and `.db` files from the working tree
   and leave history alone. The repo keeps only a plain-text export, one line per tool and per container, in a
   stable sort order so that diffs show real changes.
8. **No failure alerts for now.** A failed build shows as a failed Actions run.

## Facts about the starting point (16 Dec 2026)

**Repo**
- It is a partial copy of shelley and doesn't install: `pyproject.toml` has no version.
- It imports modules that weren't copied: `shelley.tags`, `shelley.utils.globals`,
  `shelley.utils.constants`, `shelley.search.base`. The originals are in
  `/home/bioshell/shelley`. `tags.py` also needs `_vendor/conda_version.py` (keep its licence
  file) and one exception from `errors.py`.
- Dependencies, scripts, URLs and docs still describe shelley.
- `search_index.db` covers only the 3,055 container names matched to bio.tools.
- shelley's deleted refresh workflow and comparison script are in this repo's git history.
  Find them with `git log --diff-filter=D -- .github`.
- `gh` is not installed. Disk space is tight (3.5 GB free), so check `df -h` before fetching
  RSEc, and delete working copies afterwards.

**Sources**

| Source | Where | Notes |
|---|---|---|
| Galaxy containers | `/cvmfs/singularity.galaxyproject.org/all` | Mounted here. 129,148 entries across 13,910 tool names in the last snapshot. Includes `mulled-v*` containers, whose tags are hashes, and a few untagged files |
| Galaxy reference data | `/cvmfs/data.galaxyproject.org/{managed,byhand}/location/` | 120 `.loc` files with about 18,400 data rows. Column names come from each folder's `tool_data_table_conf.xml`. Read only these small files, never the data |
| RSEc content | github.com/research-software-ecosystem/content, branch `master` | Sparse-clone only `data/` and `imports/`; the full repo is several GB. CC BY 4.0, so ship an attribution table |
| EESSI | https://www.eessi.io/api_data/data/eessi_api_metadata_software.json | 12.7 MB. 1,078 software names, 3,453 versions, with module name, toolchain, CPU and GPU architectures, and an `extensions` list (bundled R and Python packages) |

**RSEc merge.** RSEc-Atlas already groups records that describe the same tool, in
`backend/merge_data_files.py` (one Python file, MIT,
github.com/research-software-ecosystem/RSEc-Atlas). Reuse it pinned to commit
`0de4c10802e1117b7d4baa62b0df69e42bffa840`. It uses hard-coded paths relative to itself and
writes website files, so decide whether to run it as is or vendor the grouping functions
with attribution. Don't write your own grouping logic.

## Phases

### 1. Clean
Apply decisions 2 and 7, except for the text export. Give the package a
version and correct metadata, keeping the existing authors and licence. Cut dependencies to
what the builders use, with embeddings as an optional extra, and regenerate `uv.lock`. Port
the useful builder tests to the house style. Remove docs that describe shelley rather than
this repo. Add a small CI workflow for lint, types and tests, modelled on shelley's `ci.yml`.

Done when a clean `uv sync` works, pytest, ruff and mypy pass, and no import of `shelley`
remains.

### 2. Schema
Have `architect` sample all four sources and write `docs/schema.md`: tables, columns, types,
keys, indexes, and example queries. The schema must answer:
- what does a tool do?
- can I run it, where, and in which versions?
- which reference genomes and indexes exist for it?
- how was each link made, and from which source version?

Show the user the schema and example queries before any loading code is written.

### 3. Sources
Build one module per source, each returning typed records and recording the source version,
read time and checksum. The container, reference data and EESSI modules go to three `builder`
agents in parallel. RSEc fetch and merge goes to `architect`. A source that is unreachable,
empty or has changed shape must raise a clear error, never return partial data silently.

Done when each source runs for real and its counts are explained against the table above.

### 4. Join and build
`architect` writes the matching logic. `builder` writes the database load, FTS5 table,
provenance and attribution tables, text export, unmatched report and `raw-sources` file. One
command builds everything into the git-ignored `build/`, writing to a temporary file and
renaming it only when complete.

Done when a real build passes `PRAGMA integrity_check`, every source record is accounted for,
`seurat` links to the `r-seurat` container, and a BWA index links to `bwa`. Report match rates
per source and a random sample of 20 links for the user to check.

### 5. Embeddings
Reuse the existing embedding code and input text format. Store a hash of each tool's input
text so the next build can reuse vectors from the previous database and embed only new or
changed tools. Time a sample before starting a full run.

Done when every tool has a vector and a second build reuses them. Report the first-build time
and the final size, raw and compressed. The original design assumed under 100 MB compressed:
tell the user whether that holds, and don't cut data to meet it.

### 6. Checks and publishing
**Quality gate.** One command that exits non-zero if:
- any source or link count falls more than 5 % below the last published build (counts are
  committed with the text export; the first build uses fixed minimums)
- the integrity check fails, or required provenance is missing
- a short list of known searches, in plain SQL, doesn't return the expected tools

**Workflow.** A weekly schedule plus manual start with a dry-run option that builds and checks
without publishing. Mount CVMFS with `cvmfs-contrib/github-action-cvmfs`, pin actions to commit
SHAs, and grant the least permissions that work. Create the release as a draft, upload every
file, then publish it, so a partial upload never goes live. After that, the workflow itself
commits the text export when it runs on GitHub, which also stops GitHub disabling the schedule
after 60 idle days. You only write that step; don't run it locally.

**Release files.** Fixed names, so `releases/latest/download/<name>` always works: the
compressed database, its SHA-256 checksum, and `raw-sources`.

Done when tests show that a bad build is blocked, and every workflow step that can run locally
without changing git has been run locally. List the steps that weren't.

### 7. Docs, review, handover
Write the docs for their readers, following
`/home/bioshell/shelley/.agents/skills/writing-docs/SKILL.md`:
- `README.md`: what the catalogue is, how to download it, and three useful queries
- `docs/data-sources.md`: the sources, licences and measured counts
- `docs/maintain.md`: how to build locally, read a failed run, and recover
- `docs/consumer-contract.md`: for shelley's developers. Cover file addresses, checksum
  steps, schema versioning, embedding format, and what must change in shelley's search code
  before it can switch

Then run `reviewer` once, fix confirmed problems, and rerun all checks.

Finish with a launch checklist for the user: commit and push the work, open and merge the pull
request, check repository settings (including whether branch protection blocks the workflow's export
commit), start the dry run, publish the first release, and confirm the download address works.

## Start

Read `.claude/PROGRESS.md` if it exists. Otherwise create it, check that the facts above still
hold with a few quick commands, and begin phase 1.
