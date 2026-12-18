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
