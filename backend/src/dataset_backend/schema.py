import psycopg

SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS file;
CREATE SCHEMA IF NOT EXISTS literature;
CREATE SCHEMA IF NOT EXISTS metadata;
CREATE SCHEMA IF NOT EXISTS project;

CREATE TABLE IF NOT EXISTS file.stored_object (
    id uuid PRIMARY KEY,
    original_name text NOT NULL,
    media_type text NOT NULL,
    size_bytes bigint NOT NULL CHECK (size_bytes >= 0),
    sha256 char(64) NOT NULL,
    storage_key text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS literature.literature (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(btrim(name)) > 0),
    original_id uuid NOT NULL UNIQUE,
    created_at timestamptz NOT NULL,
    updated_at timestamptz NOT NULL
);

-- Older versions kept literature metadata in this JSON column (see ADR 0016).
ALTER TABLE literature.literature DROP COLUMN IF EXISTS metadata;

CREATE TABLE IF NOT EXISTS metadata.entry (
    owner_type text NOT NULL,
    owner_id uuid NOT NULL,
    key text NOT NULL,
    value text NOT NULL,
    CONSTRAINT entry_owner_type_check CHECK (owner_type IN ('literature')),
    CONSTRAINT entry_pkey PRIMARY KEY (owner_type, owner_id, key)
);

CREATE INDEX IF NOT EXISTS entry_search_idx
    ON metadata.entry (owner_type, key, value);

CREATE TABLE IF NOT EXISTS project.project (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(btrim(name)) > 0),
    created_at timestamptz NOT NULL
);

-- Literature belongs to a project (see ADR 0018); the column stays nullable until the global library is retired.
ALTER TABLE literature.literature
    ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES project.project(id);

CREATE INDEX IF NOT EXISTS literature_project_idx
    ON literature.literature (project_id);
"""


def apply_schema(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(SCHEMA_SQL)
