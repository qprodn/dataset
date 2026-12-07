from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.ga.domain import GaPair
from dataset_backend.literature.domain import LiteratureNotFound

_COLUMNS = """
id, project_id, literature_id, pair_number,
genre_title, genre_desc, audience_title, audience_desc,
is_active, created_at, updated_at
"""

_SELECT = f"SELECT {_COLUMNS} FROM literature.ga_pair"


class PostgresGaPairRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def list(self, project_id: UUID, literature_id: UUID) -> list[GaPair]:
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                {_SELECT}
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                ORDER BY pair_number
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchall()
        return [self._pair(row) for row in rows]

    def list_active(self, project_id: UUID, literature_id: UUID) -> list[GaPair]:
        """Active pairs of a literature that still exists (kept chunks inherit none)."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT pair.id, pair.project_id, pair.literature_id,
                       pair.pair_number, pair.genre_title, pair.genre_desc,
                       pair.audience_title, pair.audience_desc, pair.is_active,
                       pair.created_at, pair.updated_at
                FROM literature.ga_pair pair
                JOIN literature.literature
                  ON literature.literature.id = pair.literature_id
                 AND literature.literature.project_id = pair.project_id
                WHERE pair.project_id = %(project_id)s
                  AND pair.literature_id = %(literature_id)s
                  AND pair.is_active
                ORDER BY pair.pair_number
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchall()
        return [self._pair(row) for row in rows]

    def get(
        self, project_id: UUID, literature_id: UUID, ga_pair_id: UUID
    ) -> GaPair | None:
        with self._connect() as connection:
            row = connection.execute(
                f"""
                {_SELECT}
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                  AND id = %(ga_pair_id)s
                """,
                {
                    "project_id": project_id,
                    "literature_id": literature_id,
                    "ga_pair_id": ga_pair_id,
                },
            ).fetchone()
        return None if row is None else self._pair(row)

    def replace_all(
        self, project_id: UUID, literature_id: UUID, pairs: Sequence[GaPair]
    ) -> list[GaPair]:
        with self._connect() as connection:
            _lock_literature(connection, project_id, literature_id)
            connection.execute(
                """
                UPDATE question.question
                SET ga_pair_id = NULL
                WHERE ga_pair_id IN (
                    SELECT id FROM literature.ga_pair
                    WHERE project_id = %(project_id)s
                      AND literature_id = %(literature_id)s
                )
                """,
                {"project_id": project_id, "literature_id": literature_id},
            )
            connection.execute(
                """
                DELETE FROM literature.ga_pair
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                """,
                {"project_id": project_id, "literature_id": literature_id},
            )
            if pairs:
                _insert(connection, project_id, literature_id, pairs)
            rows = connection.execute(
                f"""
                {_SELECT}
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                ORDER BY pair_number
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchall()
        return [self._pair(row) for row in rows]

    def append(
        self, project_id: UUID, literature_id: UUID, pairs: Sequence[GaPair]
    ) -> list[GaPair]:
        with self._connect() as connection:
            _lock_literature(connection, project_id, literature_id)
            row = connection.execute(
                """
                SELECT COALESCE(max(pair_number), 0) AS max_number
                FROM literature.ga_pair
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchone()
            start = 0 if row is None else int(row["max_number"])
            numbered = [
                replace(pair, pair_number=start + index)
                for index, pair in enumerate(pairs, start=1)
            ]
            if numbered:
                _insert(connection, project_id, literature_id, numbered)
            rows = connection.execute(
                f"""
                {_SELECT}
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                ORDER BY pair_number
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchall()
        return [self._pair(row) for row in rows]

    def set_active(
        self,
        project_id: UUID,
        literature_id: UUID,
        ga_pair_id: UUID,
        is_active: bool,
    ) -> GaPair | None:
        with self._connect() as connection:
            row = connection.execute(
                f"""
                UPDATE literature.ga_pair
                SET is_active = %(is_active)s, updated_at = %(updated_at)s
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                  AND id = %(ga_pair_id)s
                RETURNING {_COLUMNS}
                """,
                {
                    "project_id": project_id,
                    "literature_id": literature_id,
                    "ga_pair_id": ga_pair_id,
                    "is_active": is_active,
                    "updated_at": datetime.now(UTC),
                },
            ).fetchone()
        return None if row is None else self._pair(row)

    def delete(
        self, project_id: UUID, literature_id: UUID, ga_pair_id: UUID
    ) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """
                DELETE FROM literature.ga_pair
                WHERE project_id = %(project_id)s
                  AND literature_id = %(literature_id)s
                  AND id = %(ga_pair_id)s
                RETURNING id
                """,
                {
                    "project_id": project_id,
                    "literature_id": literature_id,
                    "ga_pair_id": ga_pair_id,
                },
            ).fetchone()
            if row is None:
                return False
            connection.execute(
                """
                UPDATE question.question
                SET ga_pair_id = NULL
                WHERE ga_pair_id = %(ga_pair_id)s
                """,
                {"ga_pair_id": ga_pair_id},
            )
        return True

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _pair(self, row: Any) -> GaPair:
        pair_id = row["id"]
        project_id = row["project_id"]
        literature_id = row["literature_id"]
        pair_number = row["pair_number"]
        is_active = row["is_active"]
        created_at = row["created_at"]
        updated_at = row["updated_at"]
        if not isinstance(pair_id, UUID) or not isinstance(project_id, UUID):
            raise TypeError("ga pair and project ids must be uuids")
        if not isinstance(literature_id, UUID):
            raise TypeError("ga pair literature ids must be uuids")
        if not isinstance(pair_number, int):
            raise TypeError("ga pair numbers must be integers")
        if not isinstance(is_active, bool):
            raise TypeError("ga pair is_active must be a boolean")
        if not isinstance(created_at, datetime) or not isinstance(updated_at, datetime):
            raise TypeError("ga pair timestamps must be datetimes")
        for key in (
            "genre_title",
            "genre_desc",
            "audience_title",
            "audience_desc",
        ):
            if not isinstance(row[key], str):
                raise TypeError("ga pair titles and descriptions must be strings")
        return GaPair(
            id=pair_id,
            project_id=project_id,
            literature_id=literature_id,
            pair_number=pair_number,
            genre_title=row["genre_title"],
            genre_desc=row["genre_desc"],
            audience_title=row["audience_title"],
            audience_desc=row["audience_desc"],
            is_active=is_active,
            created_at=_utc(created_at),
            updated_at=_utc(updated_at),
        )


def _lock_literature(
    connection: psycopg.Connection[DictRow], project_id: UUID, literature_id: UUID
) -> None:
    row = connection.execute(
        """
        SELECT id FROM literature.literature
        WHERE id = %(literature_id)s AND project_id = %(project_id)s
        FOR UPDATE
        """,
        {"literature_id": literature_id, "project_id": project_id},
    ).fetchone()
    if row is None:
        raise LiteratureNotFound(literature_id)


def _insert(
    connection: psycopg.Connection[DictRow],
    project_id: UUID,
    literature_id: UUID,
    pairs: Sequence[GaPair],
) -> None:
    connection.execute(
        """
        INSERT INTO literature.ga_pair (
            id, project_id, literature_id, pair_number,
            genre_title, genre_desc, audience_title, audience_desc,
            is_active, created_at, updated_at
        )
        SELECT item.id, %(project_id)s, %(literature_id)s, item.pair_number,
               item.genre_title, item.genre_desc,
               item.audience_title, item.audience_desc,
               item.is_active, item.created_at, item.updated_at
        FROM unnest(
            %(ids)s::uuid[], %(pair_numbers)s::int[],
            %(genre_titles)s::text[], %(genre_descs)s::text[],
            %(audience_titles)s::text[], %(audience_descs)s::text[],
            %(is_actives)s::boolean[],
            %(created_ats)s::timestamptz[], %(updated_ats)s::timestamptz[]
        ) AS item(
            id, pair_number, genre_title, genre_desc,
            audience_title, audience_desc, is_active, created_at, updated_at
        )
        """,
        {
            "project_id": project_id,
            "literature_id": literature_id,
            "ids": [pair.id for pair in pairs],
            "pair_numbers": [pair.pair_number for pair in pairs],
            "genre_titles": [pair.genre_title for pair in pairs],
            "genre_descs": [pair.genre_desc for pair in pairs],
            "audience_titles": [pair.audience_title for pair in pairs],
            "audience_descs": [pair.audience_desc for pair in pairs],
            "is_actives": [pair.is_active for pair in pairs],
            "created_ats": [pair.created_at for pair in pairs],
            "updated_ats": [pair.updated_at for pair in pairs],
        },
    )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
