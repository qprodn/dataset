from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

import psycopg
from psycopg.rows import DictRow, dict_row

from dataset_backend.file.domain import ObjectNotFound, StoredObject


class LocalObjectStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def put(self, storage_key: str, body: bytes) -> None:
        path = self._path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    def get(self, storage_key: str) -> bytes:
        return self._existing_path(storage_key).read_bytes()

    def open(self, storage_key: str) -> BinaryIO:
        return self._existing_path(storage_key).open("rb")

    def delete(self, storage_key: str) -> None:
        self._path(storage_key).unlink(missing_ok=True)

    def _existing_path(self, storage_key: str) -> Path:
        path = self._path(storage_key)
        if not path.is_file():
            raise ObjectNotFound(UUID(storage_key))
        return path

    def _path(self, storage_key: str) -> Path:
        return self._root / storage_key


class PostgresObjectRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def add(self, stored: StoredObject) -> None:
        with psycopg.connect(self._database_url, autocommit=True) as connection:
            connection.execute(
                """
                INSERT INTO file.stored_object (
                    id, original_name, media_type, size_bytes, sha256, storage_key, created_at
                ) VALUES (
                    %(id)s, %(original_name)s, %(media_type)s, %(size_bytes)s,
                    %(sha256)s, %(storage_key)s, %(created_at)s
                )
                """,
                {
                    "id": stored.id,
                    "original_name": stored.original_name,
                    "media_type": stored.media_type,
                    "size_bytes": stored.size_bytes,
                    "sha256": stored.sha256,
                    "storage_key": stored.storage_key,
                    "created_at": stored.created_at,
                },
            )

    def get(self, object_id: UUID) -> StoredObject | None:
        with psycopg.Connection[DictRow].connect(
            self._database_url,
            autocommit=True,
            row_factory=dict_row,
        ) as connection:
            row = connection.execute(
                """
                SELECT id, original_name, media_type, size_bytes, sha256, storage_key, created_at
                FROM file.stored_object
                WHERE id = %(id)s
                """,
                {"id": object_id},
            ).fetchone()
        if row is None:
            return None
        return StoredObject(
            id=row["id"],
            original_name=row["original_name"],
            media_type=row["media_type"],
            size_bytes=row["size_bytes"],
            sha256=row["sha256"].strip(),
            storage_key=row["storage_key"],
            created_at=_utc(row["created_at"]),
        )

    def delete(self, object_id: UUID) -> None:
        with psycopg.connect(self._database_url, autocommit=True) as connection:
            connection.execute(
                "DELETE FROM file.stored_object WHERE id = %(id)s",
                {"id": object_id},
            )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
