from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class LiteratureNotFound(Exception):
    def __init__(self, literature_id: UUID) -> None:
        self.literature_id = literature_id
        super().__init__(f"literature {literature_id} was not found")


class InvalidName(Exception):
    def __init__(self) -> None:
        super().__init__("name is required")


class InvalidMetadata(Exception):
    def __init__(self) -> None:
        super().__init__("metadata must be an object of strings")


class UnsupportedOriginal(Exception):
    def __init__(self, filename: str) -> None:
        self.filename = filename
        super().__init__("original type is not accepted")


class InvalidLiteratureQuery(Exception):
    def __init__(self) -> None:
        super().__init__("metadata key and value must both be set")


@dataclass(frozen=True)
class Literature:
    id: UUID
    name: str
    metadata: dict[str, str]
    original_id: UUID
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class LiteratureChange:
    name: str | None = None
    metadata: dict[str, str] | None = None


@dataclass(frozen=True)
class LiteratureQuery:
    name: str | None = None
    metadata_key: str | None = None
    metadata_value: str | None = None


class LiteratureRepository(Protocol):
    def add(self, literature: Literature) -> None: ...

    def get(self, literature_id: UUID) -> Literature | None: ...

    def list(self, query: LiteratureQuery) -> list[Literature]: ...

    def save(self, literature: Literature) -> None: ...

    def delete(self, literature_id: UUID) -> None: ...


def literature_query(
    name: str | None,
    metadata_key: str | None,
    metadata_value: str | None,
) -> LiteratureQuery:
    cleaned_name = None if name is None or name.strip() == "" else name.strip()
    key_set = metadata_key is not None and metadata_key.strip() != ""
    value_set = metadata_value is not None and metadata_value.strip() != ""
    if key_set != value_set:
        raise InvalidLiteratureQuery()
    return LiteratureQuery(
        name=cleaned_name,
        metadata_key=metadata_key if key_set else None,
        metadata_value=metadata_value if value_set else None,
    )


def require_name(name: str) -> str:
    cleaned = name.strip()
    if cleaned == "":
        raise InvalidName()
    return cleaned


def require_metadata(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InvalidMetadata()
    metadata: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise InvalidMetadata()
        metadata[key] = item
    return metadata
