from typing import Any

import psycopg
import pytest

from dataset_backend.schema import LiteratureWithoutProject, apply_schema


def test_startup_drops_the_old_json_metadata_column(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            """
            ALTER TABLE literature.literature
            ADD COLUMN IF NOT EXISTS metadata jsonb NOT NULL DEFAULT '{}'::jsonb
            """
        )
        apply_schema(database_url)
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'literature' AND table_name = 'literature'
            """
        ).fetchall()

    assert "metadata" not in [column for (column,) in columns]


def test_startup_creates_the_project_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("TRUNCATE literature.literature, project.project")
        connection.execute(
            "ALTER TABLE literature.literature DROP COLUMN IF EXISTS project_id"
        )
        connection.execute("DROP TABLE IF EXISTS project.project")
        apply_schema(database_url)
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'project' AND table_name = 'project'
            """
        ).fetchall()

    assert [column for (column,) in columns] == ["id", "name", "created_at"]


def test_startup_adds_the_owning_project_to_existing_literature(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("TRUNCATE literature.literature, project.project")
        connection.execute(
            "ALTER TABLE literature.literature DROP COLUMN IF EXISTS project_id"
        )
        apply_schema(database_url)
        column = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_schema = 'literature' AND table_name = 'literature'
              AND column_name = 'project_id'
            """
        ).fetchone()
        foreign_keys = _foreign_keys(connection)

    assert column == ("NO",)
    assert foreign_keys == []


def test_a_new_database_requires_the_owning_project_from_the_start(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("DROP SCHEMA literature CASCADE")
        connection.execute("DROP SCHEMA project CASCADE")
        apply_schema(database_url)
        column = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_schema = 'literature' AND table_name = 'literature'
              AND column_name = 'project_id'
            """
        ).fetchone()
        foreign_keys = _foreign_keys(connection)

    assert column == ("NO",)
    assert foreign_keys == []


def test_startup_drops_the_foreign_key_an_older_version_created(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("TRUNCATE literature.literature, project.project")
        connection.execute(
            """
            ALTER TABLE literature.literature
            ADD CONSTRAINT literature_project_id_fkey
            FOREIGN KEY (project_id) REFERENCES project.project(id)
            """
        )
        assert _foreign_keys(connection) == ["literature_project_id_fkey"]

        apply_schema(database_url)

        assert _foreign_keys(connection) == []


def test_startup_fails_while_literature_without_a_project_remains(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("TRUNCATE literature.literature, project.project")
        connection.execute("ALTER TABLE literature.literature ALTER COLUMN project_id DROP NOT NULL")
        connection.execute(
            """
            INSERT INTO literature.literature (id, name, original_id, created_at, updated_at)
            VALUES (
                '00000000-0000-7000-8000-000000000001', '旧的文献',
                '00000000-0000-7000-8000-000000000002', now(), now()
            )
            """
        )

        with pytest.raises(LiteratureWithoutProject) as caught:
            apply_schema(database_url)

        connection.execute("DELETE FROM literature.literature WHERE project_id IS NULL")
        apply_schema(database_url)
        nullable = connection.execute(
            """
            SELECT is_nullable FROM information_schema.columns
            WHERE table_schema = 'literature' AND table_name = 'literature'
              AND column_name = 'project_id'
            """
        ).fetchone()

    assert str(caught.value) == (
        "库里还有 1 篇没有所属项目的文献，按部署说明清理后再启动。"
    )
    assert nullable == ("NO",)


def _foreign_keys(connection: psycopg.Connection[Any]) -> list[str]:
    rows = connection.execute(
        """
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'literature.literature'::regclass AND contype = 'f'
        """
    ).fetchall()
    return [name for (name,) in rows]
