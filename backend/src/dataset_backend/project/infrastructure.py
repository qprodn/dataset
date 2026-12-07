from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.domain import Project


class PostgresProjectRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, project: Project) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                INSERT INTO project.project (id, name, created_at)
                VALUES (%(id)s, %(name)s, %(created_at)s)
                """,
                self._params(project),
            )

    def get(self, project_id: UUID) -> Project | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, name, created_at, selected_model_id
                FROM project.project
                WHERE id = %(id)s
                """,
                {"id": project_id},
            ).fetchone()
            if row is None:
                return None
            counts = _literature_counts(connection, [project_id])
        return self._project(row, counts.get(project_id, 0))

    def list(self, params: PageParams) -> PageResult[Project]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, name, created_at, selected_model_id
                FROM project.project
                ORDER BY id DESC
                LIMIT %(limit)s OFFSET %(offset)s
                """,
                {"limit": params.limit, "offset": params.offset},
            ).fetchall()
            counts = _literature_counts(connection, [row["id"] for row in rows])
            counted = connection.execute(
                "SELECT count(*) AS total FROM project.project"
            ).fetchone()
        total = 0 if counted is None else counted["total"]
        return PageResult(
            items=[self._project(row, counts.get(row["id"], 0)) for row in rows],
            total=total,
        )

    def set_selected_model(self, project_id: UUID, model_id: UUID | None) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                UPDATE project.project
                SET selected_model_id = %(model_id)s
                WHERE id = %(project_id)s
                """,
                {"project_id": project_id, "model_id": model_id},
            )

    def get_setting(self, project_id: UUID, key: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT value FROM project.setting
                WHERE project_id = %(project_id)s AND key = %(key)s
                """,
                {"project_id": project_id, "key": key},
            ).fetchone()
        return None if row is None else row["value"]

    def set_setting(self, project_id: UUID, key: str, value: str) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                INSERT INTO project.setting (project_id, key, value)
                VALUES (%(project_id)s, %(key)s, %(value)s)
                ON CONFLICT (project_id, key) DO UPDATE SET value = EXCLUDED.value
                """,
                {"project_id": project_id, "key": key, "value": value},
            )

    def delete_setting(self, project_id: UUID, key: str) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """DELETE FROM project.setting WHERE project_id = %(project_id)s AND key = %(key)s""",
                {"project_id": project_id, "key": key},
            )

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _params(self, project: Project) -> dict[str, object]:
        return {"id": project.id, "name": project.name, "created_at": project.created_at}

    def _project(self, row: Mapping[str, Any], literature_count: int) -> Project:
        project_id = row["id"]
        name = row["name"]
        created_at = row["created_at"]
        if not isinstance(project_id, UUID):
            raise TypeError("project ids must be uuids")
        if not isinstance(name, str):
            raise TypeError("project name must be a string")
        if not isinstance(created_at, datetime):
            raise TypeError("project timestamps must be datetimes")
        if not isinstance(literature_count, int):
            raise TypeError("project literature counts must be integers")
        selected_model_id = row["selected_model_id"]
        if selected_model_id is not None and not isinstance(selected_model_id, UUID):
            raise TypeError("project selected model ids must be uuids")
        return Project(
            id=project_id,
            name=name,
            created_at=_utc(created_at),
            literature_count=literature_count,
            selected_model_id=selected_model_id,
        )


def _literature_counts(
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


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
