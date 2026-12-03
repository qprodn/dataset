import psycopg

from dataset_backend.schema import apply_schema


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
