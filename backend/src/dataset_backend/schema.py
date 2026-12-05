import psycopg


class LiteratureWithoutProject(Exception):
    """The database still holds literature that belongs to no project."""


SCHEMA_SQL = """
CREATE SCHEMA IF NOT EXISTS chunk;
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

CREATE TABLE IF NOT EXISTS project.project (
    id uuid PRIMARY KEY,
    name text NOT NULL CHECK (length(btrim(name)) > 0),
    created_at timestamptz NOT NULL
);

-- Every piece of literature belongs to a project (see ADR 0018). The application
-- enforces that; the database keeps no foreign keys.
CREATE TABLE IF NOT EXISTS literature.literature (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL,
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
    CONSTRAINT entry_owner_type_check CHECK (owner_type IN ('literature', 'chunk')),
    CONSTRAINT entry_pkey PRIMARY KEY (owner_type, owner_id, key)
);

CREATE INDEX IF NOT EXISTS entry_search_idx
    ON metadata.entry (owner_type, key, value);

-- Databases from before chunks get the wider owner type here (see ADR 0016).
-- A CHECK constraint cannot be altered in place, so drop and re-add it; the
-- drop makes the re-add safe to repeat on every startup.
ALTER TABLE metadata.entry DROP CONSTRAINT IF EXISTS entry_owner_type_check;
ALTER TABLE metadata.entry ADD CONSTRAINT entry_owner_type_check
    CHECK (owner_type IN ('literature', 'chunk'));

-- Chunks are split and uploaded by the external program, one batch per
-- literature (see ADR 0019). The application enforces that every chunk
-- belongs to the literature's project; the database keeps no foreign keys.
-- Deleting a literature removes its chunks by default, or keeps them with the
-- literature name recorded at upload time (see ADR 0018).
CREATE TABLE IF NOT EXISTS chunk.chunk (
    id uuid PRIMARY KEY,
    project_id uuid NOT NULL,
    literature_id uuid NOT NULL,
    source_name text NOT NULL,
    content text NOT NULL CHECK (length(btrim(content)) > 0),
    created_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS chunk_literature_idx
    ON chunk.chunk (literature_id);

-- Databases from before ADR 0018 get the owning project here, still optional;
-- apply_schema then refuses to start while project-less literature remain.
ALTER TABLE literature.literature
    ADD COLUMN IF NOT EXISTS project_id uuid;

-- An earlier version linked literature to its project with a foreign key.
ALTER TABLE literature.literature
    DROP CONSTRAINT IF EXISTS literature_project_id_fkey;

CREATE INDEX IF NOT EXISTS literature_project_idx
    ON literature.literature (project_id);
"""

REQUIRED_PROJECT_SQL = (
    "ALTER TABLE literature.literature ALTER COLUMN project_id SET NOT NULL;"
)


def apply_schema(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(SCHEMA_SQL)
        leftover = connection.execute(
            "SELECT count(*) FROM literature.literature WHERE project_id IS NULL"
        ).fetchone()
        remaining = 0 if leftover is None else leftover[0]
        if remaining:
            raise LiteratureWithoutProject(
                f"库里还有 {remaining} 篇没有所属项目的文献，按部署说明清理后再启动。"
            )
        connection.execute(REQUIRED_PROJECT_SQL)
