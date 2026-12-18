# Progress

**Current phase:** 4 (Load and build) finished 18 Dec 2026; waiting for the user (phase report, staging). Phase 1 staged for the user; phase 2 approved.

## Facts rechecked (17 Dec 2026)

All hold: 129,573 container entries (was 129,148), 120 `.loc` files with 18,391 data rows,
EESSI JSON reachable, RSEc-Atlas HEAD is still the pinned commit. Disk is tighter than
recorded: 2.9 GB free.

## Decisions

- Core package has no runtime dependencies. `rich` was only a progress bar, replaced by log
  lines. `numpy` and `fastembed` are the `embeddings` extra.
- Deleted `assess_coverage.py` and `assess_regression_tools.py`: they read
  `toolfinder_meta.yaml`, which isn't in this repo.
- `tags.py` is copied without `latest()`, which nothing here calls, so `errors.py` isn't needed.
- Both docs deleted: they described shelley's data files and refresh process. Phase 7 writes
  new ones.
- Renames use `git mv` (user permitted it on 17 Dec; all other git writes stay off limits).
- The three old builder scripts stay working until phases 3 and 4 replace them.

## Decisions changed by the user (17 Dec 2026), overriding the prompt

- **Distribution (replaces decision 7's release wording and decision 4's `raw-sources`):** one
  release per build with a dated tag and fixed file names, so `releases/latest/download/<name>`
  always works. The workflow keeps the N newest releases and deletes older ones (N = 8, one
  setting). No manual approval. The database is never committed: it would pass GitHub's 100 MB
  file limit and add a full copy to history weekly.
- **Raw sources:** sorted, readable text copies of the in-place sources (CVMFS listing, EESSI,
  `.loc` files) are committed under `data/` with the text export. RSEc is recorded by commit.
- **Provenance:** a `source` table in the database (settled). The sidecar metadata format is
  open again: the user has had poor experiences with RO-Crate. A research agent is comparing
  Dublin Core, schema.org, DCAT, PROV, DataCite, Frictionless and build attestations.
  Result (17 Dec): recommends Frictionless Data Package v2 (`datapackage.json`), runner-up
  schema.org Dataset. Coordinator advises against also storing the JSON in the db (decision 4)
  and defers build attestations. Waiting for the user.
- **Alerts (replaces decision 8):** a failed run stops and alerts. Use GitHub's built-in email
  for failed scheduled runs (no code). The user didn't choose an issue-on-failure step; offer it
  again at the workflow phase.
- **Shelley code:** drop what isn't needed (`tags.py`, `_vendor/`, shelley cache paths). Where
  shelley code is truly needed, import `shelley` as a dependency rather than vendor or copy.

## Answers to the schema questions (17 Dec 2026)

1. Reference data: strict only (option B). The suffix rule (`name_suffix`) is recorded as a future
   improvement, not built. The phase 4 "BWA index links to bwa" done-test is dropped.
2. EESSI extensions: open. Measured on RSEc `2c9eed5`: 549 extension names link by normalised name
   alone, 207 when the tool also has a matching Bioconda record (194 R, 12 Python, 1 Perl). The
   stricter rule drops real packages (ANCOMBC, AUCell, Biopython) whose RSEc folder lacks a Bioconda
   record; name alone keeps generic names (Babel, CGI, Clone).
3. Database licence CC BY 4.0. TODO: find the licences of the Galaxy container listing, Galaxy
   reference data and EESSI metadata.
4. Contact for the metadata: the user's university email (given in the conversation).
5. `mulled-v2` containers stay unmatched.
6. Exact names match before normalised ones.
7. No sidecar file. The `source` and `meta` tables use Frictionless Data Package field names
   (coordinator's reading of "a table with the sources and the fields in frictionless datapackage").

## Scope change (18 Dec 2026)

- **Cross-source linking is descoped.** Priority: every source's data captured in the database.
  `link` and `unmatched` leave the schema; what we learnt goes in `docs/linking-notes.md`. Phase 4
  becomes load + build without matching; its "seurat → r-seurat" and BWA done-tests are dropped.
  A tool is still one merged RSEc record (RSEc's own grouping, not cross-source linking).
- Answer 7 confirmed: no sidecar file.
- The EESSI extension rule is moot until linking returns (counts in linking-notes).

## Tasks

- [x] Delete search code, data files, shelley docs
- [x] Port package, tests, metadata, CI
- [x] Coordinator recheck: 77 tests pass (76 + 1 skip without embeddings), ruff and mypy clean,
  lock 73 -> 47 packages, rebuilt index identical to the old one (3,055 tools, vectors not compared)

- [x] embedding.py: shelley cache paths removed; fastembed default cache (FASTEMBED_CACHE_PATH). 72 tests pass
- [x] Phase 2: `docs/schema.md` (architect). Coordinator check: DDL runs, all 13 query blocks run.
  Tool = merged RSEc record (48,515). About 140 MB raw, 63 MB gzipped. RSEc-Atlas merge vendored
  unmodified (needs PyYAML). Strict naming links only 14 of 89 data tables, not bwa: conflicts with
  the phase 4 done-test. Six questions asked, plus the sidecar format.

- [x] `shelley_db/sources/base.py` (coordinator): SourceInfo, SourceError, sha256, utc_now
- [x] Phase 3 sources, real runs (18 Dec): containers 129,746 entries / 13,964 names (CVMFS rev 14443);
  refdata 129 files / 103 tables / 20,714 rows / 107,982 fields; EESSI 3,453 modules / 54,629 arch /
  54 arch map / 18,160 extensions; RSEc 2c9eed5: 48,497 tools, 62,094 records, 195,375 EDAM rows,
  55 folders dropped by the Atlas merge (bare biocontainers.yaml or unread files), 752 tools without
  description. 174 tests pass.
- [x] Schema descoped to source capture; `docs/linking-notes.md` written, plus research ideas
- [x] Consistency fix: EESSI dataclasses; shared `cvmfs_revision` in base.py ("unknown" if missing)
- [x] Licence review (18 Dec). RSEc: CC-BY-4.0, cite "Research Software Ecosystem (RSEc) metadata
  commons", doi:10.5281/zenodo.23798642, note changes. Galaxy refdata, Singularity listing, EESSI: no
  licence stated anywhere (store NULL + attribution line). The user's AFL-3.0 note for .loc files was
  wrong (Galaxy code is MIT from 26.0; idc is MIT but isn't these files); build-bot has no licence.
  Risk: EESSI `description` text comes from GPL-2.0 easyconfigs, and EESSI is EU-based (database
  right). Suggested: ask EESSI/api_data and Galaxy for an explicit licence; NOTICE next to committed
  copies; release notice that CC BY covers our compilation only. builds.txt is harvested from UCSC.
- User (18 Dec): keep the citation rule (enterobase merge accepted), leave record-less Atlas tools,
  capture untyped-.json bio.tools records (architect follow-up running), then phase 4.
- [x] Untyped bio.tools .json captured (verified: 48 rsec tests pass, lint/mypy clean). Real run at
  2c9eed5: 48,549 tools, 63,094 records (+129 untyped biotools), 195,517 EDAM; 3 dropped (imagej2,
  2 HTML-escaped JSON-LD). 122 folders have named + untyped biotools (named wins columns). 12
  record-less Atlas tools left. nanosv/biocontainers.json now captured (bare biocontainers.json rule; 51 rsec tests pass; records 63,095 by arithmetic, real build will confirm). RSEc files staged for the user.
- [x] Phase 4 build verified by coordinator (18 Dec): 185 tests, lint/mypy clean; build/shelley.db
  integrity ok, user_version 1, 92.4 MB raw / 23.2 MB gz without vectors, 5m13s. tool 48,549,
  rsec_record 63,094 (pre-nanosv), tool_edam 195,517, container 129,824 (rev 14447), eessi 3,453,
  refdata rows 20,714. data/ 57 MB. FTS 'bwa' by bm25 doesn't rank tool bwa in the top 8 (ranking is
  shelley's concern; note for phase 7 / column weights). Builder now doing schema.md updates + rebuild.
- [x] Phase 4 rebuild verified: rsec_record 63,095 (nanosv biocontainers.json in), container 129,881
  (CVMFS rev 14449), integrity ok, 92.4 MB raw / 23.2 MB gz, 5m21s. schema.md updated (licences none
  stated, meta omits empty keys, section 7 measured sizes, section 5 -> schema.sql).
- Was: Phase 4 builder running: schema.sql + build.py + `shelley-db build` CLI, atomic write to
  build/shelley.db, exports + data/sources copies + NOTICE.md, source attribution lines, real build.
  Keeps build_search_index.py, tags.py, conda_version until phase 5 (embedding text format).
- [ ] Phase 4: delete `tags.py`, `_vendor/conda_version.py` + licence, `tests/test_tags.py` and the
  three old `scripts/` when the new build replaces them

## Open questions

- RSEc dropped folders (2c9eed5): 55. 46 hold only a bare `biocontainers.yaml`: 22 of them have a
  complete twin differing by case or -/_ (BLAST/blast, HTSlib/htslib, Spades/spades…), 24 have none
  (allcatchr, bamdst, dask, diann, testci, biodocker_base_image…). 9 hold only files the merge doesn't
  read (bioplex_2.0.json, imagej2.galaxy.jsonld, HTML-escaped names). User to decide whether to drop.
- User answers (18 Dec): dedupe citations; include Debian EDAM; keep EESSI descriptions for now.
  Citation counts are bio.tools `publication[].metadata.citationCount` (Europe PMC); user says these
  are very inaccurate. Decided: keep the column, deduplicated by DOI/PMID/PMCID, with a caveat.
- User answers (18 Dec, later): keep all dropped folders as tools under their own name (twins stay
  separate; twin pairs noted in linking-notes); drop folders holding only untyped .json. Also
  capturing the 871 bare biocontainers.yaml files as records (all-source-data priority).
- [x] Architect pass on rsec.py done (verified: 191 passed, ruff/format/mypy clean). Real run at
  2c9eed5: 48,543 tools, 62,965 records (+871 bare biocontainers.yaml), 195,470 EDAM (+95 Debian,
  17 of 77 Debian terms don't match bio.tools labels), 9 dropped (6 untyped .json, imagej2 JSON-LD,
  2 HTML-escaped BioImage JSON-LD). Citations: 23 tools changed. Open: enterobase PMCID merge;
  13 Atlas tools with no rsec_record rows (only oeb.metrics.json / untyped .json); 5 of the 6
  untyped-.json folders are bio.tools records with a biotoolsID.
- Was: Architect pass on rsec.py running: kept folders, bare biocontainers.yaml, citation dedupe,
  Debian EDAM, schema/linking-notes updates, tests, real run. The staged phase 2/3 files will
  change after it lands; restage when the user asks.
- Tool count 18 below the schema's estimate at the same commit; unexplained.

- Disk: 2.4 GB free. May be too little for the RSEc sparse clone (phases 2 and 3). Clearing the
  uv cache would free up to about 800 MB; asked the user.
- The vector test is skipped in CI, which installs only `dev`. Revisit in phase 5.
