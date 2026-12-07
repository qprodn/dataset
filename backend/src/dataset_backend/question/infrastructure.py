from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.question.domain import (
    GaPairSummary,
    Question,
    QuestionQuery,
    QuestionView,
)


def _text_pattern(text: str | None) -> str | None:
    if text is None:
        return None
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


_WHERE = """
WHERE q.project_id = %(project_id)s
AND (
    %(literature_id)s::uuid IS NULL
    OR c.literature_id = %(literature_id)s
)
AND (
    %(chunk_id)s::uuid IS NULL
    OR q.chunk_id = %(chunk_id)s
)
AND (
    %(text_pattern)s::text IS NULL
    OR q.text ILIKE %(text_pattern)s ESCAPE '\\'
)
"""

_SELECT = """
SELECT q.id, q.project_id, q.chunk_id, q.text, q.ga_pair_id, q.created_at,
       c.source_name,
       literature.literature.name AS literature_name,
       ga.genre_title, ga.audience_title
FROM question.question q
JOIN chunk.chunk c ON c.id = q.chunk_id
LEFT JOIN literature.literature ON literature.literature.id = c.literature_id
LEFT JOIN literature.ga_pair ga ON ga.id = q.ga_pair_id
"""


class PostgresQuestionRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, question: Question) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                INSERT INTO question.question (
                    id, project_id, chunk_id, text, ga_pair_id, created_at
                ) VALUES (
                    %(id)s, %(project_id)s, %(chunk_id)s, %(text)s,
                    %(ga_pair_id)s, %(created_at)s
                )
                """,
                {
                    "id": question.id,
                    "project_id": question.project_id,
                    "chunk_id": question.chunk_id,
                    "text": question.text,
                    "ga_pair_id": question.ga_pair_id,
                    "created_at": question.created_at,
                },
            )

    def get(self, project_id: UUID, question_id: UUID) -> Question | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, chunk_id, text, ga_pair_id, created_at
                FROM question.question
                WHERE project_id = %(project_id)s AND id = %(question_id)s
                """,
                {"project_id": project_id, "question_id": question_id},
            ).fetchone()
        return None if row is None else self._question(row)

    def view(self, project_id: UUID, question_id: UUID) -> QuestionView | None:
        with self._connect() as connection:
            row = connection.execute(
                f"""
                {_SELECT}
                WHERE q.project_id = %(project_id)s AND q.id = %(question_id)s
                """,
                {"project_id": project_id, "question_id": question_id},
            ).fetchone()
        return None if row is None else self._view(row)

    def list(
        self, project_id: UUID, query: QuestionQuery, params: PageParams
    ) -> PageResult[QuestionView]:
        filters: dict[str, Any] = {
            "project_id": project_id,
            "literature_id": query.literature_id,
            "chunk_id": query.chunk_id,
            "text_pattern": _text_pattern(query.text),
        }
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                {_SELECT}
                {_WHERE}
                ORDER BY q.id
                LIMIT %(limit)s OFFSET %(offset)s
                """,
                filters | {"limit": params.limit, "offset": params.offset},
            ).fetchall()
            counted = connection.execute(
                f"""
                SELECT count(*) AS total
                FROM question.question q
                JOIN chunk.chunk c ON c.id = q.chunk_id
                {_WHERE}
                """,
                filters,
            ).fetchone()
        total = 0 if counted is None else counted["total"]
        return PageResult(items=[self._view(row) for row in rows], total=total)

    def update_text(self, question: Question) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                UPDATE question.question
                SET text = %(text)s
                WHERE project_id = %(project_id)s AND id = %(id)s
                """,
                {
                    "id": question.id,
                    "project_id": question.project_id,
                    "text": question.text,
                },
            )

    def delete(self, project_id: UUID, question_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                "DELETE FROM question.question WHERE project_id = %(project_id)s AND id = %(id)s",
                {"project_id": project_id, "id": question_id},
            )

    def chunk_exists(self, project_id: UUID, chunk_id: UUID) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1 FROM chunk.chunk
                WHERE project_id = %(project_id)s AND id = %(chunk_id)s
                """,
                {"project_id": project_id, "chunk_id": chunk_id},
            ).fetchone()
        return row is not None

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _question(self, row: Any) -> Question:
        question_id = row["id"]
        project_id = row["project_id"]
        chunk_id = row["chunk_id"]
        text = row["text"]
        ga_pair_id = row["ga_pair_id"]
        created_at = row["created_at"]
        if not isinstance(question_id, UUID) or not isinstance(project_id, UUID):
            raise TypeError("question and project ids must be uuids")
        if not isinstance(chunk_id, UUID):
            raise TypeError("question chunk ids must be uuids")
        if ga_pair_id is not None and not isinstance(ga_pair_id, UUID):
            raise TypeError("question ga pair ids must be uuids")
        if not isinstance(text, str):
            raise TypeError("question text must be a string")
        if not isinstance(created_at, datetime):
            raise TypeError("question timestamps must be datetimes")
        return Question(
            id=question_id,
            project_id=project_id,
            chunk_id=chunk_id,
            text=text,
            ga_pair_id=ga_pair_id,
            created_at=_utc(created_at),
        )

    def _view(self, row: Any) -> QuestionView:
        source_name = row["source_name"]
        literature_name = row["literature_name"]
        genre_title = row["genre_title"]
        audience_title = row["audience_title"]
        if not isinstance(source_name, str):
            raise TypeError("question source names must be strings")
        if literature_name is not None and not isinstance(literature_name, str):
            raise TypeError("question literature names must be strings")
        ga_pair = None
        if genre_title is not None or audience_title is not None:
            if not isinstance(genre_title, str) or not isinstance(audience_title, str):
                raise TypeError("question ga pair titles must be strings")
            ga_pair = GaPairSummary(
                id=row["ga_pair_id"],
                genre_title=genre_title,
                audience_title=audience_title,
            )
        return QuestionView(
            question=self._question(row),
            ga_pair=ga_pair,
            source_name=source_name,
            literature_name=literature_name,
        )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
