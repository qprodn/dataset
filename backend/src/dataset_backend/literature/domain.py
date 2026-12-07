from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from dataset_backend.pagination import PageParams, PageResult


class LiteratureNotFound(Exception):
    def __init__(self, literature_id: UUID) -> None:
        self.literature_id = literature_id
        super().__init__(f"literature {literature_id} was not found")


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


class LiteratureHasQuestions(Exception):
    """文献的旧文本块上还有问题：删文献或重传整组前要先删问题。"""

    def __init__(self) -> None:
        super().__init__("literature has chunks with questions; delete the questions first")


@dataclass(frozen=True)
class Literature:
    id: UUID
    project_id: UUID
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
    without_ga_pairs: bool = False


class LiteratureRepository(Protocol):
    def add(self, literature: Literature) -> None: ...

    def get(self, project_id: UUID, literature_id: UUID) -> Literature | None: ...

    def list(
        self, project_id: UUID, query: LiteratureQuery, params: PageParams
    ) -> PageResult[Literature]: ...

    def save(self, literature: Literature) -> None: ...

    def delete(self, project_id: UUID, literature_id: UUID) -> None: ...

    def delete_with_chunks(self, project_id: UUID, literature_id: UUID) -> None: ...


def literature_query(
    name: str | None,
    metadata_keys: Sequence[str],
    metadata_values: Sequence[str],
    metadata_has: Sequence[str],
    without_ga_pairs: bool | None = None,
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
    return LiteratureQuery(
        name=cleaned_name,
        matches=tuple(matches),
        has_keys=has_keys,
        without_ga_pairs=bool(without_ga_pairs),
    )


def require_metadata(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InvalidMetadata()
    metadata: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise InvalidMetadata()
        metadata[key] = item
    return metadata
