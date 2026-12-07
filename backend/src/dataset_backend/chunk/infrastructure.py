from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.chunk.domain import Chunk, ChunkQuery, ProjectChunk
from dataset_backend.literature.domain import LiteratureHasQuestions, LiteratureNotFound
from dataset_backend.metadata.domain import CHUNK, MetadataOwner
from dataset_backend.metadata.infrastructure import (
    load_entries,
    load_many_entries,
    replace_entries,
)
from dataset_backend.pagination import PageParams, PageResult


class PostgresChunkRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def replace_all(
        self, project_id: UUID, literature_id: UUID, chunks: Sequence[Chunk]
    ) -> list[Chunk]:
        with psycopg.connect(self._database_url) as connection:
            # 锁住文献行：同一篇的并发上传串行化，也兜住校验之后文献被并发删掉的竞态。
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
            # 检查放在同一把文献行锁里、和整组覆盖同一个事务：并发上传不能绕过，
            # 带问题的旧批次一条都不删。
            if chunks_have_questions(connection, literature_id):
                raise LiteratureHasQuestions()
            delete_chunks_for_literature(connection, literature_id)
            connection.execute(
                """
                INSERT INTO chunk.chunk (
                    id, project_id, literature_id, source_name, content, created_at
                )
                SELECT item.id, %(project_id)s, %(literature_id)s,
                       item.source_name, item.content, item.created_at
                FROM unnest(
                    %(ids)s::uuid[], %(source_names)s::text[],
                    %(contents)s::text[], %(created_ats)s::timestamptz[]
                ) AS item(id, source_name, content, created_at)
                """,
                {
                    "project_id": project_id,
                    "literature_id": literature_id,
                    "ids": [chunk.id for chunk in chunks],
                    "source_names": [chunk.source_name for chunk in chunks],
                    "contents": [chunk.content for chunk in chunks],
                    "created_ats": [chunk.created_at for chunk in chunks],
                },
            )
            for chunk in chunks:
                replace_entries(connection, _owner(chunk.id), chunk.metadata)
        return list(chunks)

    def list(self, project_id: UUID, literature_id: UUID) -> list[Chunk]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, project_id, literature_id, source_name, content, created_at
                FROM chunk.chunk
                WHERE project_id = %(project_id)s AND literature_id = %(literature_id)s
                ORDER BY id
                """,
                {"project_id": project_id, "literature_id": literature_id},
            ).fetchall()
            entries = load_many_entries(connection, CHUNK, [row["id"] for row in rows])
        return [self._chunk(row, entries.get(row["id"], {})) for row in rows]

    def get(
        self, project_id: UUID, literature_id: UUID, chunk_id: UUID
    ) -> Chunk | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, literature_id, source_name, content, created_at
                FROM chunk.chunk
                WHERE project_id = %(project_id)s AND literature_id = %(literature_id)s
                  AND id = %(chunk_id)s
                """,
                {
                    "project_id": project_id,
                    "literature_id": literature_id,
                    "chunk_id": chunk_id,
                },
            ).fetchone()
            if row is None:
                return None
            metadata = load_entries(connection, _owner(chunk_id))
        return self._chunk(row, metadata)

    def get_in_project(self, project_id: UUID, chunk_id: UUID) -> Chunk | None:
        """Look a chunk up by project alone, for routes without a literature id."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, literature_id, source_name, content, created_at
                FROM chunk.chunk
                WHERE project_id = %(project_id)s AND id = %(chunk_id)s
                """,
                {"project_id": project_id, "chunk_id": chunk_id},
            ).fetchone()
            if row is None:
                return None
            metadata = load_entries(connection, _owner(chunk_id))
        return self._chunk(row, metadata)

    def list_project(
        self, project_id: UUID, query: ChunkQuery, params: PageParams
    ) -> PageResult[ProjectChunk]:
        filters = {
            "project_id": project_id,
            "literature_id": query.literature_id,
            "has_questions": query.has_questions,
        }
        where = """
        WHERE c.project_id = %(project_id)s
        AND (%(literature_id)s::uuid IS NULL OR c.literature_id = %(literature_id)s)
        AND (
            %(has_questions)s::boolean IS NULL
            OR (%(has_questions)s::boolean AND counted.total > 0)
            OR (NOT %(has_questions)s::boolean AND counted.total = 0)
        )
        """
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT c.id, c.project_id, c.literature_id, c.source_name,
                       c.content, c.created_at, counted.total AS question_count,
                       literature.literature.name AS literature_name
                FROM chunk.chunk c
                LEFT JOIN literature.literature
                       ON literature.literature.id = c.literature_id
                CROSS JOIN LATERAL (
                    SELECT count(*) AS total
                    FROM question.question q
                    WHERE q.chunk_id = c.id
                ) counted
                {where}
                ORDER BY c.literature_id ASC NULLS LAST, c.id
                LIMIT %(limit)s OFFSET %(offset)s
                """,
                filters | {"limit": params.limit, "offset": params.offset},
            ).fetchall()
            entries = load_many_entries(
                connection, CHUNK, [row["id"] for row in rows]
            )
            counted = connection.execute(
                f"""
                SELECT count(*) AS total
                FROM chunk.chunk c
                CROSS JOIN LATERAL (
                    SELECT count(*) AS total
                    FROM question.question q
                    WHERE q.chunk_id = c.id
                ) counted
                {where}
                """,
                filters,
            ).fetchone()
        total = 0 if counted is None else counted["total"]
        return PageResult(
            items=[
                self._project_chunk(row, entries.get(row["id"], {})) for row in rows
            ],
            total=total,
        )

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _project_chunk(
        self, row: Mapping[str, Any], metadata: dict[str, str]
    ) -> ProjectChunk:
        literature_name = row["literature_name"]
        question_count = row["question_count"]
        if literature_name is not None and not isinstance(literature_name, str):
            raise TypeError("chunk literature names must be strings")
        if not isinstance(question_count, int):
            raise TypeError("chunk question counts must be integers")
        return ProjectChunk(
            chunk=self._chunk(row, metadata),
            question_count=question_count,
            literature_name=literature_name,
        )

    def _chunk(self, row: Mapping[str, Any], metadata: dict[str, str]) -> Chunk:
        chunk_id = row["id"]
        project_id = row["project_id"]
        literature_id = row["literature_id"]
        source_name = row["source_name"]
        content = row["content"]
        created_at = row["created_at"]
        if not isinstance(chunk_id, UUID):
            raise TypeError("chunk ids must be uuids")
        if not isinstance(project_id, UUID) or not isinstance(literature_id, UUID):
            raise TypeError("chunk project and literature ids must be uuids")
        if not isinstance(source_name, str) or not isinstance(content, str):
            raise TypeError("chunk source name and content must be strings")
        if not isinstance(created_at, datetime):
            raise TypeError("chunk timestamps must be datetimes")
        return Chunk(
            id=chunk_id,
            project_id=project_id,
            literature_id=literature_id,
            source_name=source_name,
            content=content,
            metadata=metadata,
            created_at=_utc(created_at),
        )


def chunks_have_questions(
    connection: psycopg.Connection[Any], literature_id: UUID
) -> bool:
    """这篇文献的文本块上有没有问题（不管问题属于哪个项目，按块编号算）。"""
    row = connection.execute(
        """
        SELECT 1
        FROM question.question q
        JOIN chunk.chunk c ON c.id = q.chunk_id
        WHERE c.literature_id = %(id)s
        LIMIT 1
        """,
        {"id": literature_id},
    ).fetchone()
    return row is not None


def delete_chunks_for_literature(
    connection: psycopg.Connection[Any], literature_id: UUID
) -> None:
    """同一个事务里删一篇文献的全部文本块和这些块的文本块 metadata（删除无残留）。

    上传的整组覆盖和删除文献的连带删除共用这里，都带着自己那个事务的连接来。
    """
    connection.execute(
        """
        DELETE FROM metadata.entry
        WHERE owner_type = 'chunk'
          AND owner_id = ANY (SELECT id FROM chunk.chunk WHERE literature_id = %(id)s)
        """,
        {"id": literature_id},
    )
    connection.execute(
        "DELETE FROM chunk.chunk WHERE literature_id = %(id)s",
        {"id": literature_id},
    )


def _owner(chunk_id: UUID) -> MetadataOwner:
    return MetadataOwner(type=CHUNK, id=chunk_id)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
