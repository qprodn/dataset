from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.chunk.infrastructure import (
    chunks_have_questions,
    delete_chunks_for_literature,
)
from dataset_backend.literature.domain import (
    Literature,
    LiteratureHasQuestions,
    LiteratureNotFound,
    LiteratureQuery,
)
from dataset_backend.metadata.domain import LITERATURE, MetadataOwner
from dataset_backend.metadata.infrastructure import (
    delete_entries,
    load_entries,
    load_many_entries,
    replace_entries,
)
from dataset_backend.pagination import PageParams, PageResult


def _name_pattern(name: str | None) -> str | None:
    if name is None:
        return None
    escaped = name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# 列表和 COUNT 共用同一段筛选，保证 total 数的确实是列表筛出来的那批。
_MATCH_WHERE = """
WHERE project_id = %(project_id)s
AND (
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
AND (
    NOT %(without_ga_pairs)s::boolean
    OR NOT EXISTS (
        SELECT 1 FROM literature.ga_pair pair
        WHERE pair.project_id = literature.literature.project_id
          AND pair.literature_id = literature.literature.id
    )
)
"""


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

    def get(self, project_id: UUID, literature_id: UUID) -> Literature | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, name, original_id, created_at, updated_at
                FROM literature.literature
                WHERE id = %(id)s AND project_id = %(project_id)s
                """,
                {"id": literature_id, "project_id": project_id},
            ).fetchone()
            if row is None:
                return None
            metadata = load_entries(connection, _owner(literature_id))
        return self._literature(row, metadata)

    def list(
        self, project_id: UUID, query: LiteratureQuery, params: PageParams
    ) -> PageResult[Literature]:
        filters = {
            "project_id": project_id,
            "name_pattern": _name_pattern(query.name),
            "match_keys": [match.key for match in query.matches],
            "match_values": [match.value for match in query.matches],
            "has_keys": list(query.has_keys),
            "without_ga_pairs": query.without_ga_pairs,
        }
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT id, project_id, name, original_id, created_at, updated_at
                FROM literature.literature
                {_MATCH_WHERE}
                ORDER BY id DESC
                LIMIT %(limit)s OFFSET %(offset)s
                """,
                filters | {"limit": params.limit, "offset": params.offset},
            ).fetchall()
            counted = connection.execute(
                f"""
                SELECT count(*) AS total
                FROM literature.literature
                {_MATCH_WHERE}
                """,
                filters,
            ).fetchone()
            entries = load_many_entries(
                connection, LITERATURE, [row["id"] for row in rows]
            )
        total = 0 if counted is None else counted["total"]
        return PageResult(
            items=[self._literature(row, entries.get(row["id"], {})) for row in rows],
            total=total,
        )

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

    def delete(self, project_id: UUID, literature_id: UUID) -> None:
        """删文献和它的 GA 对，文本块和问题留下；问题的 GA 归属置空。"""
        with psycopg.connect(self._database_url) as connection:
            self._delete(connection, project_id, literature_id, delete_chunks=False)

    def delete_with_chunks(self, project_id: UUID, literature_id: UUID) -> None:
        """连带删文献、它的 GA 对和全部文本块；块上有问题就整体拒绝。"""
        with psycopg.connect(self._database_url) as connection:
            self._delete(connection, project_id, literature_id, delete_chunks=True)

    def _delete(
        self,
        connection: psycopg.Connection[Any],
        project_id: UUID,
        literature_id: UUID,
        *,
        delete_chunks: bool,
    ) -> None:
        # 锁住文献行：文献删除和文本块整组覆盖串行化，也兜住校验之后文献被并发删掉的竞态。
        locked = connection.execute(
            """
            SELECT id FROM literature.literature
            WHERE id = %(literature_id)s AND project_id = %(project_id)s
            FOR UPDATE
            """,
            {"literature_id": literature_id, "project_id": project_id},
        ).fetchone()
        if locked is None:
            raise LiteratureNotFound(literature_id)
        if delete_chunks and chunks_have_questions(connection, literature_id):
            raise LiteratureHasQuestions()
        # GA 对随文献删；引用它们的现有问题保留，只把归属置空。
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
        connection.execute(
            """
            DELETE FROM literature.literature
            WHERE id = %(literature_id)s AND project_id = %(project_id)s
            """,
            {"literature_id": literature_id, "project_id": project_id},
        )
        delete_entries(connection, _owner(literature_id))
        if delete_chunks:
            delete_chunks_for_literature(connection, literature_id)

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
        if not isinstance(project_id, UUID):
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


def _owner(literature_id: UUID) -> MetadataOwner:
    return MetadataOwner(type=LITERATURE, id=literature_id)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
