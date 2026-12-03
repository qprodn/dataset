from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.literature.domain import Literature, LiteratureQuery
from dataset_backend.metadata.domain import LITERATURE, MetadataOwner
from dataset_backend.metadata.infrastructure import (
    delete_entries,
    load_entries,
    load_many_entries,
    replace_entries,
)


def _name_pattern(name: str | None) -> str | None:
    if name is None:
        return None
    escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class PostgresLiteratureRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, literature: Literature) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                INSERT INTO literature.literature (
                    id, project_id, name, original_id, created_at, updated_at
                ) VALUES (
                    %(id)s, %(project_id)s, %(name)s, %(original_id)s,
                    %(created_at)s, %(updated_at)s
                )
                """,
                self._params(literature),
            )
            replace_entries(connection, _owner(literature.id), literature.metadata)

    def get(self, literature_id: UUID) -> Literature | None:
        return self._fetch(literature_id, None)

    def get_in_project(self, project_id: UUID, literature_id: UUID) -> Literature | None:
        return self._fetch(literature_id, project_id)

    def _fetch(
        self, literature_id: UUID, project_id: UUID | None
    ) -> Literature | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, name, original_id, created_at, updated_at
                FROM literature.literature
                WHERE id = %(id)s
                  AND (%(project_id)s::uuid IS NULL OR project_id = %(project_id)s)
                """,
                {"id": literature_id, "project_id": project_id},
            ).fetchone()
            if row is None:
                return None
            metadata = load_entries(connection, _owner(literature_id))
        return self._literature(row, metadata)

    def list(self, query: LiteratureQuery) -> list[Literature]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, project_id, name, original_id, created_at, updated_at
                FROM literature.literature
                WHERE (
                    %(name_pattern)s::text IS NULL
                    OR name LIKE %(name_pattern)s ESCAPE '\\'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM unnest(%(match_keys)s::text[], %(match_values)s::text[])
                        AS wanted(entry_key, entry_value)
                    WHERE NOT EXISTS (
                        SELECT 1 FROM metadata.entry entry
                        WHERE entry.owner_type = 'literature'
                          AND entry.owner_id = literature.literature.id
                          AND entry.key = wanted.entry_key
                          AND entry.value = wanted.entry_value
                    )
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM unnest(%(has_keys)s::text[]) AS wanted(entry_key)
                    WHERE NOT EXISTS (
                        SELECT 1 FROM metadata.entry entry
                        WHERE entry.owner_type = 'literature'
                          AND entry.owner_id = literature.literature.id
                          AND entry.key = wanted.entry_key
                    )
                )
                ORDER BY created_at DESC, id DESC
                """,
                {
                    "name_pattern": _name_pattern(query.name),
                    "match_keys": [match.key for match in query.matches],
                    "match_values": [match.value for match in query.matches],
                    "has_keys": list(query.has_keys),
                },
            ).fetchall()
            entries = load_many_entries(
                connection, LITERATURE, [row["id"] for row in rows]
            )
        return [self._literature(row, entries.get(row["id"], {})) for row in rows]

    def list_in_project(self, project_id: UUID) -> list[Literature]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, project_id, name, original_id, created_at, updated_at
                FROM literature.literature
                WHERE project_id = %(project_id)s
                ORDER BY created_at DESC, id DESC
                """,
                {"project_id": project_id},
            ).fetchall()
            entries = load_many_entries(
                connection, LITERATURE, [row["id"] for row in rows]
            )
        return [self._literature(row, entries.get(row["id"], {})) for row in rows]

    def save(self, literature: Literature) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                UPDATE literature.literature
                SET name = %(name)s, updated_at = %(updated_at)s
                WHERE id = %(id)s
                """,
                self._params(literature),
            )
            replace_entries(connection, _owner(literature.id), literature.metadata)

    def delete(self, literature_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                "DELETE FROM literature.literature WHERE id = %(id)s",
                {"id": literature_id},
            )
            delete_entries(connection, _owner(literature_id))

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _params(self, literature: Literature) -> dict[str, object]:
        return {
            "id": literature.id,
            "project_id": literature.project_id,
            "name": literature.name,
            "original_id": literature.original_id,
            "created_at": literature.created_at,
            "updated_at": literature.updated_at,
        }

    def _literature(self, row: Mapping[str, Any], metadata: dict[str, str]) -> Literature:
        literature_id = row["id"]
        project_id = row["project_id"]
        original_id = row["original_id"]
        name = row["name"]
        created_at = row["created_at"]
        updated_at = row["updated_at"]
        if not isinstance(literature_id, UUID) or not isinstance(original_id, UUID):
            raise TypeError("literature ids must be uuids")
        if project_id is not None and not isinstance(project_id, UUID):
            raise TypeError("literature project ids must be uuids")
        if not isinstance(name, str):
            raise TypeError("literature name must be a string")
        if not isinstance(created_at, datetime) or not isinstance(updated_at, datetime):
            raise TypeError("literature timestamps must be datetimes")
        return Literature(
            id=literature_id,
            project_id=project_id,
            name=name,
            metadata=metadata,
            original_id=original_id,
            created_at=_utc(created_at),
            updated_at=_utc(updated_at),
        )


def count_by_project(
    connection: psycopg.Connection[Any], project_ids: Sequence[UUID]
) -> dict[UUID, int]:
    with connection.cursor(row_factory=dict_row) as cursor:
        rows = cursor.execute(
            """
            SELECT project_id, count(*) AS total
            FROM literature.literature
            WHERE project_id = ANY(%(project_ids)s)
            GROUP BY project_id
            """,
            {"project_ids": list(project_ids)},
        ).fetchall()
    return {row["project_id"]: row["total"] for row in rows}


def _owner(literature_id: UUID) -> MetadataOwner:
    return MetadataOwner(type=LITERATURE, id=literature_id)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
