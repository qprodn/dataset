from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Json

from dataset_backend.literature.domain import Literature, LiteratureQuery


def _name_pattern(name: str | None) -> str | None:
    if name is None:
        return None
    escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class PostgresLiteratureRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, literature: Literature) -> None:
        with psycopg.connect(self._database_url, autocommit=True) as connection:
            connection.execute(
                """
                INSERT INTO literature.literature (
                    id, name, metadata, original_id, created_at, updated_at
                ) VALUES (
                    %(id)s, %(name)s, %(metadata)s, %(original_id)s, %(created_at)s, %(updated_at)s
                )
                """,
                self._params(literature),
            )

    def get(self, literature_id: UUID) -> Literature | None:
        with psycopg.Connection[DictRow].connect(
            self._database_url,
            autocommit=True,
            row_factory=dict_row,
        ) as connection:
            row = connection.execute(
                """
                SELECT id, name, metadata, original_id, created_at, updated_at
                FROM literature.literature
                WHERE id = %(id)s
                """,
                {"id": literature_id},
            ).fetchone()
        if row is None:
            return None
        return self._literature(row)

    def list(self, query: LiteratureQuery) -> list[Literature]:
        with psycopg.Connection[DictRow].connect(
            self._database_url,
            autocommit=True,
            row_factory=dict_row,
        ) as connection:
            rows = connection.execute(
                """
                SELECT id, name, metadata, original_id, created_at, updated_at
                FROM literature.literature
                WHERE (
                    %(name_pattern)s::text IS NULL
                    OR name LIKE %(name_pattern)s ESCAPE '\\'
                )
                AND (
                    %(metadata_key)s::text IS NULL
                    OR metadata ->> %(metadata_key)s = %(metadata_value)s
                )
                ORDER BY created_at DESC, id DESC
                """,
                {
                    "name_pattern": _name_pattern(query.name),
                    "metadata_key": query.metadata_key,
                    "metadata_value": query.metadata_value,
                },
            ).fetchall()
        return [self._literature(row) for row in rows]

    def save(self, literature: Literature) -> None:
        with psycopg.connect(self._database_url, autocommit=True) as connection:
            connection.execute(
                """
                UPDATE literature.literature
                SET name = %(name)s, metadata = %(metadata)s, updated_at = %(updated_at)s
                WHERE id = %(id)s
                """,
                self._params(literature),
            )

    def delete(self, literature_id: UUID) -> None:
        with psycopg.connect(self._database_url, autocommit=True) as connection:
            connection.execute(
                "DELETE FROM literature.literature WHERE id = %(id)s",
                {"id": literature_id},
            )

    def _params(self, literature: Literature) -> dict[str, object]:
        return {
            "id": literature.id,
            "name": literature.name,
            "metadata": Json(literature.metadata),
            "original_id": literature.original_id,
            "created_at": literature.created_at,
            "updated_at": literature.updated_at,
        }

    def _literature(self, row: Mapping[str, Any]) -> Literature:
        raw_metadata = row["metadata"]
        if not isinstance(raw_metadata, dict):
            raise TypeError("literature metadata must be an object")
        metadata: dict[str, str] = {}
        for key, value in raw_metadata.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise TypeError("literature metadata must be strings")
            metadata[key] = value
        literature_id = row["id"]
        original_id = row["original_id"]
        name = row["name"]
        created_at = row["created_at"]
        updated_at = row["updated_at"]
        if not isinstance(literature_id, UUID) or not isinstance(original_id, UUID):
            raise TypeError("literature ids must be uuids")
        if not isinstance(name, str):
            raise TypeError("literature name must be a string")
        if not isinstance(created_at, datetime) or not isinstance(updated_at, datetime):
            raise TypeError("literature timestamps must be datetimes")
        return Literature(
            id=literature_id,
            name=name,
            metadata=metadata,
            original_id=original_id,
            created_at=_utc(created_at),
            updated_at=_utc(updated_at),
        )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
