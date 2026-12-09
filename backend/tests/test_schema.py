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

    assert [column for (column,) in columns] == [
        "id",
        "name",
        "created_at",
        "selected_model_id",
        "deleted_at",
    ]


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


def test_startup_creates_the_chunk_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'chunk' AND table_name = 'chunk'
            ORDER BY ordinal_position
            """
        ).fetchall()
        foreign_keys = connection.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'chunk.chunk'::regclass AND contype = 'f'
            """
        ).fetchall()

    assert [column for (column,) in columns] == [
        "id",
        "project_id",
        "literature_id",
        "source_name",
        "content",
        "created_at",
    ]
    assert [name for (name,) in foreign_keys] == []


def test_startup_widens_the_metadata_owner_type_for_existing_databases(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        # 模拟 0016 时期的老库：约束只认文献。
        connection.execute(
            "ALTER TABLE metadata.entry DROP CONSTRAINT entry_owner_type_check"
        )
        connection.execute(
            "ALTER TABLE metadata.entry ADD CONSTRAINT entry_owner_type_check"
            " CHECK (owner_type IN ('literature'))"
        )

        apply_schema(database_url)
        apply_schema(database_url)

        connection.execute(
            """
            INSERT INTO metadata.entry (owner_type, owner_id, key, value)
            VALUES ('chunk', '00000000-0000-7000-8000-000000000001', '段落', '前言')
            """
        )
        remaining = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'chunk'
              AND owner_id = '00000000-0000-7000-8000-000000000001'
            """
        ).fetchone()

    assert remaining == (1,)


def test_chunk_table_rejects_a_blank_content(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        with pytest.raises(psycopg.errors.CheckViolation):
            connection.execute(
                """
                INSERT INTO chunk.chunk (
                    id, project_id, literature_id, source_name, content, created_at
                ) VALUES (
                    '00000000-0000-7000-8000-000000000001',
                    '00000000-0000-7000-8000-000000000002',
                    '00000000-0000-7000-8000-000000000003',
                    '给水泵运行规程', '   ', now()
                )
                """
            )


def test_startup_creates_the_model_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'project' AND table_name = 'model'
            ORDER BY ordinal_position
            """
        ).fetchall()

    assert [column for (column,) in columns] == [
        "id",
        "project_id",
        "name",
        "base_url",
        "api_key",
        "model_name",
        "created_at",
        "updated_at",
    ]


def test_startup_adds_an_optional_selected_model_to_existing_projects(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "ALTER TABLE project.project DROP COLUMN IF EXISTS selected_model_id"
        )

        apply_schema(database_url)
        apply_schema(database_url)

        column = connection.execute(
            """
            SELECT data_type, is_nullable FROM information_schema.columns
            WHERE table_schema = 'project' AND table_name = 'project'
              AND column_name = 'selected_model_id'
            """
        ).fetchone()

    assert column == ("uuid", "YES")


def test_startup_adds_an_optional_deleted_at_to_existing_projects(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "ALTER TABLE project.project DROP COLUMN IF EXISTS deleted_at"
        )

        apply_schema(database_url)
        apply_schema(database_url)

        column = connection.execute(
            """
            SELECT data_type, is_nullable FROM information_schema.columns
            WHERE table_schema = 'project' AND table_name = 'project'
              AND column_name = 'deleted_at'
            """
        ).fetchone()

    assert column == ("timestamp with time zone", "YES")


def test_startup_creates_the_ga_pair_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'literature' AND table_name = 'ga_pair'
            ORDER BY ordinal_position
            """
        ).fetchall()
        connection.execute(
            """
            INSERT INTO literature.ga_pair (
                id, project_id, literature_id, pair_number,
                genre_title, audience_title, created_at, updated_at
            ) VALUES (
                '00000000-0000-7000-8000-000000000001',
                '00000000-0000-7000-8000-000000000002',
                '00000000-0000-7000-8000-000000000003',
                1, '培训材料', '新员工', now(), now()
            )
            """
        )
        defaults = connection.execute(
            """
            SELECT is_active, genre_desc, audience_desc
            FROM literature.ga_pair
            WHERE id = '00000000-0000-7000-8000-000000000001'
            """
        ).fetchone()
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute(
                """
                INSERT INTO literature.ga_pair (
                    id, project_id, literature_id, pair_number,
                    genre_title, audience_title, created_at, updated_at
                ) VALUES (
                    '00000000-0000-7000-8000-000000000004',
                    '00000000-0000-7000-8000-000000000002',
                    '00000000-0000-7000-8000-000000000003',
                    1, '考试', '持证人员', now(), now()
                )
                """
            )
        connection.execute(
            """
            INSERT INTO literature.ga_pair (
                id, project_id, literature_id, pair_number,
                genre_title, audience_title, created_at, updated_at
            ) VALUES (
                '00000000-0000-7000-8000-000000000005',
                '00000000-0000-7000-8000-000000000002',
                '00000000-0000-7000-8000-000000000006',
                1, '考试', '持证人员', now(), now()
            )
            """
        )

    assert [column for (column,) in columns] == [
        "id",
        "project_id",
        "literature_id",
        "pair_number",
        "genre_title",
        "genre_desc",
        "audience_title",
        "audience_desc",
        "is_active",
        "created_at",
        "updated_at",
    ]
    assert defaults == (True, "", "")


def test_startup_creates_the_question_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'question' AND table_name = 'question'
            ORDER BY ordinal_position
            """
        ).fetchall()
        connection.execute(
            """
            INSERT INTO question.question (
                id, project_id, chunk_id, text, ga_pair_id, created_at
            ) VALUES (
                '00000000-0000-7000-8000-000000000001',
                '00000000-0000-7000-8000-000000000002',
                '00000000-0000-7000-8000-000000000003',
                '给水泵启动前要检查什么？', NULL, now()
            )
            """
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            connection.execute(
                """
                INSERT INTO question.question (
                    id, project_id, chunk_id, text, ga_pair_id, created_at
                ) VALUES (
                    '00000000-0000-7000-8000-000000000004',
                    '00000000-0000-7000-8000-000000000002',
                    '00000000-0000-7000-8000-000000000003',
                    '   ', NULL, now()
                )
                """
            )

    assert [column for (column,) in columns] == [
        "id",
        "project_id",
        "chunk_id",
        "text",
        "ga_pair_id",
        "created_at",
    ]


def test_question_table_indexes_project_chunk_and_ga_pair_without_foreign_keys(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        indexes = connection.execute(
            """
            SELECT indexname FROM pg_indexes
            WHERE schemaname = 'question' AND tablename = 'question'
            """
        ).fetchall()
        foreign_keys = connection.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'question.question'::regclass AND contype = 'f'
            """
        ).fetchall()

    names = [name for (name,) in indexes]
    assert "question_project_idx" in names
    assert "question_chunk_idx" in names
    assert "question_ga_pair_idx" in names
    assert foreign_keys == []


def test_ga_pair_rejects_a_blank_title(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        for column in ("genre_title", "audience_title"):
            values = {
                "genre_title": "培训材料",
                "audience_title": "新员工",
            }
            values[column] = "   "
            with pytest.raises(psycopg.errors.CheckViolation):
                connection.execute(
                    """
                    INSERT INTO literature.ga_pair (
                        id, project_id, literature_id, pair_number,
                        genre_title, audience_title, created_at, updated_at
                    ) VALUES (
                        '00000000-0000-7000-8000-000000000001',
                        '00000000-0000-7000-8000-000000000002',
                        '00000000-0000-7000-8000-000000000003',
                        2, %(genre_title)s, %(audience_title)s, now(), now()
                    )
                    """,
                    values,
                )


def test_ga_pair_indexes_its_literature_and_project_without_foreign_keys(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        indexes = connection.execute(
            """
            SELECT indexname FROM pg_indexes
            WHERE schemaname = 'literature' AND tablename = 'ga_pair'
            """
        ).fetchall()
        foreign_keys = connection.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'literature.ga_pair'::regclass AND contype = 'f'
            """
        ).fetchall()

    names = [name for (name,) in indexes]
    assert "ga_pair_literature_idx" in names
    assert "ga_pair_project_idx" in names
    assert foreign_keys == []


def test_startup_creates_the_setting_table(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        columns = connection.execute(
            """
            SELECT column_name FROM information_schema.columns
            WHERE table_schema = 'project' AND table_name = 'setting'
            ORDER BY ordinal_position
            """
        ).fetchall()
        with pytest.raises(psycopg.errors.UniqueViolation):
            connection.execute(
                """
                INSERT INTO project.setting (project_id, key, value)
                VALUES (
                    '00000000-0000-7000-8000-000000000001', 'question_language', 'zh'
                ), (
                    '00000000-0000-7000-8000-000000000001', 'question_language', 'en'
                )
                """
            )
        with pytest.raises(psycopg.errors.NotNullViolation):
            connection.execute(
                """
                INSERT INTO project.setting (project_id, key, value)
                VALUES ('00000000-0000-7000-8000-000000000002', 'question_prompt', NULL)
                """
            )
        foreign_keys = connection.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'project.setting'::regclass AND contype = 'f'
            """
        ).fetchall()

    assert [column for (column,) in columns] == ["project_id", "key", "value"]
    assert foreign_keys == []


def test_model_table_rejects_a_blank_required_field(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        for column in ("name", "base_url", "api_key", "model_name"):
            values = {
                "name": "本地模型",
                "base_url": "http://localhost:11434/v1",
                "api_key": "sk-test",
                "model_name": "qwen2.5",
            }
            values[column] = "   "
            with pytest.raises(psycopg.errors.CheckViolation):
                connection.execute(
                    """
                    INSERT INTO project.model (
                        id, project_id, name, base_url, api_key, model_name,
                        created_at, updated_at
                    ) VALUES (
                        '00000000-0000-7000-8000-000000000001',
                        '00000000-0000-7000-8000-000000000002',
                        %(name)s, %(base_url)s, %(api_key)s, %(model_name)s,
                        now(), now()
                    )
                    """,
                    values,
                )


def test_model_table_indexes_its_project_and_has_no_foreign_keys(
    database_url: str,
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        indexes = connection.execute(
            """
            SELECT indexname FROM pg_indexes
            WHERE schemaname = 'project' AND tablename = 'model'
            """
        ).fetchall()
        foreign_keys = connection.execute(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'project.model'::regclass AND contype = 'f'
            """
        ).fetchall()

    assert "project_model_project_idx" in [name for (name,) in indexes]
    assert foreign_keys == []


def _foreign_keys(connection: psycopg.Connection[Any]) -> list[str]:
    rows = connection.execute(
        """
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'literature.literature'::regclass AND contype = 'f'
        """
    ).fetchall()
    return [name for (name,) in rows]
