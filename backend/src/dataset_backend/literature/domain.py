from collections.abc import Sequence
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
    project_id: UUID | None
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
class MetadataMatch:
    key: str
    value: str


@dataclass(frozen=True)
class LiteratureQuery:
    name: str | None = None
    matches: tuple[MetadataMatch, ...] = ()
    has_keys: tuple[str, ...] = ()


class LiteratureRepository(Protocol):
    def add(self, literature: Literature) -> None: ...

    def get(self, literature_id: UUID) -> Literature | None: ...

    def get_in_project(self, project_id: UUID, literature_id: UUID) -> Literature | None: ...

    def list(self, query: LiteratureQuery) -> list[Literature]: ...

    def list_in_project(
        self, project_id: UUID, query: LiteratureQuery
    ) -> list[Literature]: ...

    def save(self, literature: Literature) -> None: ...

    def delete(self, literature_id: UUID) -> None: ...


def literature_query(
    name: str | None,
    metadata_keys: Sequence[str],
    metadata_values: Sequence[str],
    metadata_has: Sequence[str],
) -> LiteratureQuery:
    cleaned_name = None if name is None or name.strip() == "" else name.strip()
    if len(metadata_keys) != len(metadata_values):
        raise InvalidLiteratureQuery()
    matches: list[MetadataMatch] = []
    for key, value in zip(metadata_keys, metadata_values):
        key_set = key.strip() != ""
        value_set = value.strip() != ""
        if key_set != value_set:
            raise InvalidLiteratureQuery()
        if key_set:
            matches.append(MetadataMatch(key=key, value=value))
    has_keys = tuple(key for key in metadata_has if key.strip() != "")
    return LiteratureQuery(name=cleaned_name, matches=tuple(matches), has_keys=has_keys)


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
