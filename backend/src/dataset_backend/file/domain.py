from dataclasses import dataclass
from datetime import datetime
from typing import BinaryIO, Protocol
from uuid import UUID


class ObjectNotFound(Exception):
    def __init__(self, object_id: UUID) -> None:
        self.object_id = object_id
        super().__init__(f"stored object {object_id} was not found")


@dataclass(frozen=True)
class StoredObject:
    id: UUID
    original_name: str
    media_type: str
    size_bytes: int
    sha256: str
    storage_key: str
    created_at: datetime


class ObjectRepository(Protocol):
    def add(self, stored: StoredObject) -> None: ...

    def get(self, object_id: UUID) -> StoredObject | None: ...

    def delete(self, object_id: UUID) -> None: ...


class ObjectStore(Protocol):
    def put(self, storage_key: str, body: bytes) -> None: ...

    def get(self, storage_key: str) -> bytes: ...

    def open(self, storage_key: str) -> BinaryIO: ...

    def delete(self, storage_key: str) -> None: ...
