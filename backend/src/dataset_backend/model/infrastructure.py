from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.model.domain import ProjectModel


class PostgresModelRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, model: ProjectModel) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                INSERT INTO project.model (
                    id, project_id, name, base_url, api_key, model_name,
                    created_at, updated_at
                ) VALUES (
                    %(id)s, %(project_id)s, %(name)s, %(base_url)s, %(api_key)s,
                    %(model_name)s, %(created_at)s, %(updated_at)s
                )
                """,
                {
                    "id": model.id,
                    "project_id": model.project_id,
                    "name": model.name,
                    "base_url": model.base_url,
                    "api_key": model.api_key,
                    "model_name": model.model_name,
                    "created_at": model.created_at,
                    "updated_at": model.updated_at,
                },
            )

    def list(self, project_id: UUID) -> list[ProjectModel]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, project_id, name, base_url, api_key, model_name,
                       created_at, updated_at
                FROM project.model
                WHERE project_id = %(project_id)s
                ORDER BY id
                """,
                {"project_id": project_id},
            ).fetchall()
        return [self._model(row) for row in rows]

    def get(self, project_id: UUID, model_id: UUID) -> ProjectModel | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, project_id, name, base_url, api_key, model_name,
                       created_at, updated_at
                FROM project.model
                WHERE project_id = %(project_id)s AND id = %(model_id)s
                """,
                {"project_id": project_id, "model_id": model_id},
            ).fetchone()
        return None if row is None else self._model(row)

    def save(self, model: ProjectModel) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                UPDATE project.model
                SET name = %(name)s, base_url = %(base_url)s, api_key = %(api_key)s,
                    model_name = %(model_name)s, updated_at = %(updated_at)s
                WHERE project_id = %(project_id)s AND id = %(id)s
                """,
                {
                    "id": model.id,
                    "project_id": model.project_id,
                    "name": model.name,
                    "base_url": model.base_url,
                    "api_key": model.api_key,
                    "model_name": model.model_name,
                    "updated_at": model.updated_at,
                },
            )

    def delete(self, project_id: UUID, model_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                "DELETE FROM project.model WHERE project_id = %(project_id)s AND id = %(id)s",
                {"project_id": project_id, "id": model_id},
            )

    def count(self, project_id: UUID) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT count(*) AS total FROM project.model WHERE project_id = %(project_id)s",
                {"project_id": project_id},
            ).fetchone()
        return 0 if row is None else row["total"]

    def _connect(self) -> psycopg.Connection[DictRow]:
        return psycopg.Connection[DictRow].connect(
            self._database_url,
            row_factory=dict_row,
        )

    def _model(self, row: Mapping[str, Any]) -> ProjectModel:
        model_id = row["id"]
        project_id = row["project_id"]
        name = row["name"]
        base_url = row["base_url"]
        api_key = row["api_key"]
        model_name = row["model_name"]
        created_at = row["created_at"]
        updated_at = row["updated_at"]
        if not isinstance(model_id, UUID) or not isinstance(project_id, UUID):
            raise TypeError("model and project ids must be uuids")
        if not all(
            isinstance(value, str)
            for value in (name, base_url, api_key, model_name)
        ):
            raise TypeError("model text fields must be strings")
        if not isinstance(created_at, datetime) or not isinstance(updated_at, datetime):
            raise TypeError("model timestamps must be datetimes")
        return ProjectModel(
            id=model_id,
            project_id=project_id,
            name=name,
            base_url=base_url,
            api_key=api_key,
            model_name=model_name,
            created_at=_utc(created_at),
            updated_at=_utc(updated_at),
        )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
