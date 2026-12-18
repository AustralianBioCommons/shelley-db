# Linking notes (deferred work)

Status: notes, not a design in force. Cross-source linking was descoped from schema
version 1 (see `docs/schema.md`), which only captures each source. These notes keep
what we learnt so a later phase can start from evidence, not from scratch.

"Linking" means joining a merged RSEc record (a `tool` row) to records of the other
sources: Galaxy container names, EESSI software and extensions, and Galaxy reference
data tables. RSEc-Atlas's own grouping of RSEc records into tools is *not* linking in
this sense. It stays in the schema.

All numbers come from samples taken on 2026-12-17: RSEc content at commit `2c9eed5`,
RSEc-Atlas `merge_data_files.py` at `0de4c108`, the Galaxy container listing at CVMFS
revision 14438, the reference-data `location/` folders, and the EESSI metadata file
dated 2026-12-17.

## Ground rules the user set

- Links come only from RSEc's own cross-references or from names compared exactly or
  normalised (case-folded, `-` equal to `_`). No fuzzy matching, no hand overrides.
- An exact name match wins. A normalised match is tried only when no exact match
  exists.
- When more than one tool matches at the winning level, none is linked. The candidates
  are recorded, so a report can show what competed.
- A wrong link is worse than a missing one.

## What the sources carry

| Source | Cross-reference fields seen |
|---|---|
| Bioconda record (`bioconda_<pkg>.yaml`) | `package.name`; `extra.identifiers` such as `biotools:bwa`, `usegalaxy-eu:bwa_mem`, `doi:…` |
| BioContainers record (`<id>.biocontainers.yaml`) | `name` (the Bioconda package the image is built from); `identifiers` (`biotools:bwa`, DOIs) |
| bio.tools record (`<id>.biotools.json`) | `download[].url`, sometimes `https://anaconda.org/bioconda/<pkg>` |
| Debian record (`*.debian.yaml`) | `registries[]`: `{name: bio.tools, entry: BWA}`, `{name: conda:bioconda, entry: …}` (entry case may differ from the bio.tools id) |
| Galaxy suite record (`<id>.galaxy.json`) | `bio.tool_ID`, `Suite_conda_package` (the wrapper's main requirement), `Suite_ID`, `Tool_IDs` |
| Container listing | only `<name>:<tag>`; nothing points back to RSEc |
| EESSI | software name, extension names and types; no identifiers (`identifier` is always empty) |
| Reference data | data-table names from `tool_data_table_conf.xml`; no tool ids |

So every link from containers, EESSI or reference data back to a tool must start from
the RSEc side or from a name.

## Methods considered

### RSEc cross-references (container targets)

| Method | Rule | What it produced | Verdict |
|---|---|---|---|
| `rsec_bioconda` | Bioconda record `package.name` equals a container name | Bioconda package names (data folders and imports) cover 10,392 of 12,175 plain container names exactly | Safe. Galaxy containers are built from Bioconda packages of the same name. Watch for one record in several folders (below). |
| `rsec_biocontainers` | BioContainers record `name` equals a container name | 8,971 folders have a BioContainers record; names are Bioconda package names | Safe, same reason. |
| `rsec_biotools_download` | bio.tools `download[].url` is `https://anaconda.org/bioconda/<pkg>` | Rare: 1 of 403 sampled bio.tools records (`bwa`) | Safe but adds little. |
| `rsec_debian_bioconda` | Debian `registries` entry `conda:bioconda` | Present in some of the 357 Debian records in `data/`; not counted | Probably safe; check the entry text when implementing. |
| `rsec_galaxy_conda` | Galaxy `Suite_conda_package` | Links `seurat` to container `r-seurat` (no other route finds it). Also links `artbio_bam_cleaning` to `samtools` | Not an identity link. It names the wrapper's main requirement. Keep it as its own method so readers can filter it out. RSEc-Atlas itself treats it as "loose" when the names differ and does not merge on it. |

### Names

| Method | Rule | What it produced | Verdict |
|---|---|---|---|
| `name_exact` | `tool_id`, or a `record_id` of one of the tool's RSEc records, equals the target name | See per-target counts below | Safe for containers and EESSI software. |
| `name_normalised` | Equal after case-folding and treating `-` and `_` as one; only when no exact match | Containers: 11,902 of 12,175 plain names match a folder or Bioconda name either way; 273 do not | Safe when exactly one tool matches. |

Per target, by name (folder names plus Bioconda package names):

- **Container names:** 13,960 names; 1,785 are `mulled-v2-<hash>`; of the 12,175 others,
  11,902 match and 273 do not (for example `geneml`, `xtb`, `esme_mpich_4_2_3`).
- **EESSI software:** 252 of 1,078 names match (243 against folder names alone). Most
  matches are correct identities, including utilities that Bioconda also packages
  (`jq`, `wget`, `zstd`, `GROMACS`, `ABySS`). The unmatched 820-odd are mostly
  libraries and build tools (`Meson`, `double-conversion`, `absl-py`).
- **EESSI extensions:** see below.
- **Data tables:** see below.

### Reference data (data-table names)

- Strict rules (exact, then normalised) link 14 of the 88 table names that have a file
  on disk: `checkm2`, `checkv`, `customProDB`, `deeparg`, `funannotate`, `genomad`,
  `gtdb`, `infernal`, `interproscan`, `iphop`, `liftOver`, `mitos`, `omamer`, `vibrant`.
  `bwa_indexes` does not link to `bwa`.
- **Suffix rule (considered, not adopted).** Remove one fixed suffix before matching:
  `_indexes`, `_indices`, `_index`, `_index2`, `_databases`, `_database`, `_db`, each
  with or without `_versioned`. Adds 33 tables, including `bwa_indexes` → `bwa`,
  `bowtie2_indexes` → `bowtie2`, `hisat2_indexes` → `hisat2`, `kraken2_databases` →
  `kraken2`, `busco_database` → `busco`, `bwa_mem2_indexes` → `bwa-mem2`,
  `metaphlan_database_versioned` → `metaphlan`.
  Known wrong results:
  - `fasta_indexes` → `fasta`. These are samtools `.fai` indexes, not files for the
    FASTA suite.
  - `maf_indexes` → `maf`. Galaxy MAF alignment indexes, not the `maf` tool in RSEc.
  Unsure: `tophat_indexes` → `tophat` (the files are Bowtie indexes used by TopHat),
  `picard_indexes` → `picard`, `gtdbtk_database_versioned` → `gtdbtk`.
  Verdict: unsafe as a blanket rule. If wanted later, use its own method value and a
  deny list, and review all 33 by hand once.
- Files no XML table names (31 `.loc` files plus the non-`.loc` files, 12,320 data rows,
  e.g. `microbial_data.loc`, `bwa_index.loc-pre-0.7.10`) have no table name, so no name
  rule can link them.

### EESSI extensions

3,580 distinct extension names (types `r`, `python`, `perl`, `component`, `julia`,
`ruby`, `octave`). Two rules were measured; the choice is open.

| Rule | Links | Notes |
|---|---|---|
| `name_normalised` alone (exact first) | 549 names | Collides across ecosystems. Known wrong: Python `Babel` → bio.tools `babel` (Snakemake pipelines for identifier cross-references); Perl `CGI` → `cgi` (Cancer Genome Interpreter); Perl `Clone` → `clone` (CLoNe, a clustering tool). Each `babel`/`cgi`/`clone` folder holds only a bio.tools record. |
| `name_with_bioconda` | 207 names (206 in a re-run; the rule edges differ by one) | Name matches as above *and* the tool's folder has a Bioconda record for the same package: `r-<name>` or `bioconductor-<name>` (R), `<name>` or `python-<name>` (Python), `perl-<name>` (Perl). Removes the three wrong cases above. Loses true links whose folder has no Bioconda record, e.g. `seurat` → R `Seurat`. |

Verdict: name alone is unsafe. `name_with_bioconda` looked safe on the cases checked;
it trades recall for precision, which fits the rule "a wrong link is worse".

## Ambiguous and colliding cases

- **One Bioconda record in several folders.** RSEc-Atlas reports 38 such records. Seen:
  `bioconda_breseq.yaml` in `breseq`, `breseq_bam2aln`, `breseq_bam2cov`;
  `bioconda_clustalw.yaml` in four `clustalw2_*`/`clustalw_biolib` folders;
  `bioconda_canu.yaml` in `canu` and `hicanu`; `bioconda_gmap.yaml` in `gmap` and
  `gsnap`; `bioconda_mrsfast.yaml` in `mrsfast` and `mrsfast-ultra`. `rsec_bioconda`
  is ambiguous for each; in every case seen, a folder has the exact container name, so
  `name_exact` still gives one answer.
- **61 case- or dash-colliding RSEc folders.** Pairs such as `htslib`/`HTSlib`,
  `emboss`/`EMBOSS`, `megahit`/`MEGAHIT`, `autodock-vina`/`autodock_vina`,
  `dia_umpire`/`DIA-Umpire`/`dia-umpire`. 31 container names and 3 EESSI names
  (`HTSlib`, `MEGAHIT`, `EMBOSS`) hit such a pair under normalisation. All of them also
  have an exact match, so "exact before normalised" settles every case seen. No
  container or EESSI name was found that matches two folders by normalisation and none
  exactly.
- **Mulled containers.** 1,785 `mulled-v2-<hash>` names (3,721 entries). The hash
  covers the sorted package list, so no name rule can match it. BioContainers'
  multi-package-containers list maps these hashes to package sets; adding it as a
  source would let them link to every tool in the set. Until then they stay unmatched
  with reason `mulled_hash`.
- **Untagged entries** (`bin`, `bjoern.txt`, `archive-old-builds.py`,
  `remove-old-builds.py`) are not containers; reason `not_a_container`.
- **`seurat` → `r-seurat`.** `seurat` (bio.tools + Galaxy) and `r-seurat`
  (BioContainers-only folder) are separate tools in RSEc-Atlas. Only the Galaxy
  `Suite_conda_package` connects `seurat` to the `r-seurat` container. There is no
  `bioconda_r-seurat.yaml` in RSEc today. A user can still find it by name (see
  `docs/schema.md`, section 8).

## Design kept for later

The schema-version-1 draft held these. They were tested with sample rows and all
example queries ran. They read the version 1 tables unchanged, so they can be added
later without changing any capture table.

```sql
-- Links from tools to records of the other sources, and rejected candidates.
CREATE TABLE link (
    tool_id       TEXT NOT NULL REFERENCES tool (tool_id),
    target_kind   TEXT NOT NULL CHECK (target_kind IN
                      ('container', 'eessi_software', 'eessi_extension', 'data_table')),
    target_name   TEXT NOT NULL,
    method        TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('linked', 'ambiguous')),
    matched_value TEXT NOT NULL,
    rsec_path     TEXT REFERENCES rsec_record (path),
    PRIMARY KEY (tool_id, target_kind, target_name, method)
) WITHOUT ROWID;
CREATE INDEX link_target ON link (target_kind, target_name);

-- Every linkable name with no 'linked' link, and why.
CREATE VIEW unmatched AS
WITH target (target_kind, target_name, default_reason) AS (
    SELECT DISTINCT 'container', name,
        CASE kind WHEN 'mulled' THEN 'mulled_hash'
                  WHEN 'other' THEN 'not_a_container'
                  ELSE 'no_candidate' END
    FROM container
    UNION
    SELECT DISTINCT 'eessi_software', software, 'no_candidate' FROM eessi_module
    UNION
    SELECT DISTINCT 'eessi_extension', name, 'no_candidate' FROM eessi_extension
    UNION
    SELECT DISTINCT 'data_table', table_name, 'no_candidate' FROM refdata_table
)
SELECT
    t.target_kind,
    t.target_name,
    CASE WHEN EXISTS (
            SELECT 1 FROM link l
            WHERE l.target_kind = t.target_kind AND l.target_name = t.target_name
              AND l.status = 'ambiguous')
         THEN 'ambiguous' ELSE t.default_reason END AS reason,
    (SELECT group_concat(tool_id, ' ') FROM (
        SELECT DISTINCT l.tool_id FROM link l
        WHERE l.target_kind = t.target_kind AND l.target_name = t.target_name
          AND l.status = 'ambiguous' ORDER BY l.tool_id)
    ) AS candidates
FROM target t
WHERE NOT EXISTS (
    SELECT 1 FROM link l
    WHERE l.target_kind = t.target_kind AND l.target_name = t.target_name
      AND l.status = 'linked')
UNION ALL
SELECT 'refdata_file', f.path, 'no_data_table', NULL
FROM refdata_file f
WHERE NOT EXISTS (SELECT 1 FROM refdata_table rt WHERE rt.file_id = f.file_id);
```

Why this shape:

- **Name-level targets.** A link joins a tool to a *name*: a container name (all its
  tags), an EESSI software name, an extension name, or a data-table name. Tags,
  modules and rows follow from the name.
- **One table, not one per target.** `target_kind` keeps "how was this linked" to one
  query. Separate tables would give real foreign keys but triple the provenance and
  unmatched queries.
- **Candidates are rows.** A rejected candidate is stored with `status = 'ambiguous'`,
  so the report can say which tools competed. An `ambiguous` row is kept even when
  another method links the name.
- **Provenance.** `rsec_path` names the RSEc file holding the cross-reference; with
  `source.version` (the RSEc commit) it pins the exact input. The build is
  `meta.version`.

Columns:

| Column | Meaning |
|---|---|
| `tool_id` | The tool. |
| `target_kind` | `container`, `eessi_software`, `eessi_extension` or `data_table`. |
| `target_name` | `container.name`, `eessi_module.software`, `eessi_extension.name` or `refdata_table.table_name`, exactly as in the source. |
| `method` | How the link was found (below). A pair linked two ways has two rows. |
| `status` | `linked`, or `ambiguous`: this tool was one of several candidates for the name by this method. |
| `matched_value` | The text that matched: the cross-reference value (`r-seurat`) or the compared name. |
| `rsec_path` | The RSEc file holding the cross-reference; NULL for name methods. |

Method vocabulary (free text, so new values need no schema change):
`rsec_bioconda`, `rsec_biocontainers`, `rsec_biotools_download`,
`rsec_debian_bioconda`, `rsec_galaxy_conda`, `name_exact`, `name_normalised`,
`name_with_bioconda` (extensions only), and, only if ever approved, a separate value
for the suffix rule.

`unmatched.reason` values: `ambiguous`, `no_candidate`, `mulled_hash`,
`not_a_container`, `no_data_table`. `candidates` lists the competing tool ids for
`ambiguous`.

Estimated size with today's data: about 25,000 `link` rows (most of them two methods
per container name); about 6,150 to 6,500 unmatched names (1,785 mulled, about 400
other container names, about 820 EESSI software, 3,031 or 3,373 extension names
depending on the rule, about 75 data tables, 30 files without a table).

Text exports that went with it: `data/export/links.tsv` (all `link` columns, sorted by
every column) and `data/export/unmatched.tsv` (all `unmatched` columns), plus a
`tools` column in `containers.tsv` listing linked tool ids.

Example queries that used it:

```sql
-- Containers for a tool (all tags of every linked name).
SELECT c.file_name, c.version, c.build
FROM container c
WHERE c.name IN (SELECT target_name FROM link
                 WHERE tool_id = 'bwa' AND target_kind = 'container' AND status = 'linked');

-- How each link was made.
SELECT target_kind, target_name, method, status, matched_value, rsec_path
FROM link WHERE tool_id = 'bwa' ORDER BY 1, 2, 3;

-- What is unmatched, and why.
SELECT target_kind, reason, count(*) FROM unmatched GROUP BY 1, 2;
```

## Summary: what looked safe

| Looked safe | Needs care | Looked unsafe |
|---|---|---|
| `rsec_bioconda`, `rsec_biocontainers`, `rsec_biotools_download`, `name_exact` on container and EESSI software names, `name_normalised` when exactly one tool matches, `name_with_bioconda` for extensions | `rsec_galaxy_conda` (requirement, not identity); `rsec_debian_bioconda` (not measured); one Bioconda record in several folders | Extensions by name alone (`Babel`, `CGI`, `Clone`); the data-table suffix rule (`fasta_indexes`, `maf_indexes`) |

## Ideas from a literature review (18 Dec 2026)

Not yet tested against our data. Ranked by value for the effort.

1. **Use links the sources already state.** Bioconda recipes list
   `extra: identifiers: - biotools:<id>`. A Galaxy data table can be linked through the
   data manager that fills it and the package that data manager requires
   (`bwa_mem_index_builder` fills `bwa_mem_indexes` and requires `bwa`). That would replace
   the suffix rule and avoid the `maf_indexes` error. Mulled names can be computed forward
   with `mulled-hash` from BioContainers' `multi-package-containers` combinations; a hash
   can't be reversed.
2. **Match names only within one namespace.** Normalise per ecosystem (PEP 503 for PyPI,
   case-insensitive for bio.tools and conda, case kept for CRAN) and compare an EESSI
   Python package only with Python records. Across ecosystems, require a second agreeing
   field such as a normalised homepage or repository URL. This would catch `Babel`.
3. **Make precision visible.** Keep 100 to 200 hand-labelled pairs and report precision
   and recall per method on each build. Shape the link table after SSSOM (`subject_id`,
   `predicate_id`, `object_id`, `mapping_justification`) so links can be exported:
   names as `semapv:LexicalMatching` (with `semapv:CaseNormalization` as preprocessing for
   normalised names), a cross-reference stated by a source as `semapv:UnspecifiedMatching`
   with `mapping_provider` set to that source, container to tool via Bioconda as
   `semapv:MappingChaining`. Use `skos:exactMatch` only for "same tool" and
   `skos:relatedMatch` for container or data table to tool.

The bio.tools id is the natural shared key: it is a registered prefix in identifiers.org
and Bioregistry, and RSEc's `data/` folders are keyed on it. Bioregistry has no Bioconda,
BioContainers or Galaxy prefixes, so store those as our own namespaced keys.

Further reading: the SSSOM guide to mapping justifications
(https://mapping-commons.github.io/sssom/dev/mapping-justifications/) and an interactive
introduction to record linkage (https://www.robinlinacre.com/intro_to_probabilistic_linkage/).

## Duplicated tool folders

RSEc has `data/` folders whose names differ only in case or in `-` versus `_`. The
RSEc-Atlas rule dropped 22 of them because they hold only a bare `biocontainers.yaml`
(`SSAHA2` also holds `ssaha2bioschemas.jsonld`). Since content `2c9eed5` they are
separate tools, `tool_id` = the folder name, and are not merged with their twin:
nothing in RSEc states the link.

| Dropped folder, now a tool | Variant |
|---|---|
| `Aliscore` | `aliscore` |
| `BLAST` | `blast` |
| `CCMetagen` | `ccmetagen` |
| `CellProfiler` | `cellprofiler` |
| `DIA-Umpire` | `dia-umpire`, `dia_umpire` |
| `EMBOSS` | `emboss` |
| `HTSlib` | `htslib` |
| `MEGAHIT` | `megahit` |
| `MSAmanda` | `msamanda` |
| `RAREMETAL` | `raremetal` |
| `RProteomics` | `rproteomics` |
| `SAINT` | `saint` |
| `SAM` | `sam` |
| `SSAHA2` | `ssaha2` |
| `Spades` | `spades` |
| `Stacks` | `stacks` |
| `Strelka` | `strelka` |
| `TPMCalculator` | `tpmcalculator` |
| `Telescoper` | `telescoper` |
| `metaMix` | `metamix` |
| `progressiveCactus` | `progressivecactus` |
| `relion-bin_plusmpi` | `relion-bin-plusmpi` |

Dropping the separators instead of folding them would add near-twins that may not be
the same tool: `diann`/`dia-nn`, `testci`/`test-ci`, `MSAmanda`/`ms_amanda`. Twins are
not only dropped folders: the query below finds 61 sets (63 pairs) at `2c9eed5`, most of
them two bio.tools folders (`autodock-vina`/`autodock_vina`, `fastq-screen`/`fastq_screen`).
It groups rather than self-joins, which on 48,000 rows would compare every pair.

```sql
SELECT replace(lower(tool_id), '-', '_') AS folded,
       group_concat(tool_id, ' ') AS twins
FROM (SELECT tool_id FROM tool ORDER BY tool_id)
GROUP BY folded
HAVING count(*) > 1
ORDER BY folded;
```
