import hashlib
from datetime import UTC, datetime
from typing import BinaryIO
from uuid import UUID, uuid7

from dataset_backend.file.domain import ObjectNotFound, ObjectRepository, ObjectStore, StoredObject


class FileService:
    def __init__(self, repository: ObjectRepository, store: ObjectStore) -> None:
        self._repository = repository
        self._store = store

    def store(self, original_name: str, media_type: str, body: bytes) -> StoredObject:
        object_id = uuid7()
        stored = StoredObject(
            id=object_id,
            original_name=original_name,
            media_type=media_type,
            size_bytes=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
            storage_key=str(object_id),
            created_at=datetime.now(UTC),
        )
        self._store.put(stored.storage_key, body)
        try:
            self._repository.add(stored)
        except Exception:
            self._store.delete(stored.storage_key)
            raise
        return stored

    def get(self, object_id: UUID) -> StoredObject:
        stored = self._repository.get(object_id)
        if stored is None:
            raise ObjectNotFound(object_id)
        return stored

    def read(self, object_id: UUID) -> bytes:
        stored = self._repository.get(object_id)
        if stored is None:
            raise ObjectNotFound(object_id)
        return self._store.get(stored.storage_key)

    def open(self, object_id: UUID) -> BinaryIO:
        stored = self._repository.get(object_id)
        if stored is None:
            raise ObjectNotFound(object_id)
        return self._store.open(stored.storage_key)

    def delete(self, object_id: UUID) -> None:
        stored = self._repository.get(object_id)
        if stored is None:
            return
        self._store.delete(stored.storage_key)
        self._repository.delete(object_id)
