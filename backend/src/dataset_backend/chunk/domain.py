from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from dataset_backend.pagination import PageParams, PageResult


class ChunkNotFound(Exception):
    def __init__(self, chunk_id: UUID) -> None:
        self.chunk_id = chunk_id
        super().__init__(f"chunk {chunk_id} was not found")


class EmptyChunks(Exception):
    def __init__(self) -> None:
        super().__init__("chunks must not be empty")


class InvalidContent(Exception):
    def __init__(self) -> None:
        super().__init__("content is required")


@dataclass(frozen=True)
class NewChunk:
    """上传请求里的一块：正文和它自己的文本块 metadata（metadata 由服务校验）。"""

    content: str
    metadata: object


@dataclass(frozen=True)
class ChunkQuery:
    """项目级块列表的筛选：文献和「有没有问题」。"""

    literature_id: UUID | None = None
    has_questions: bool | None = None


@dataclass(frozen=True)
class Chunk:
    id: UUID
    project_id: UUID
    literature_id: UUID
    source_name: str
    content: str
    metadata: dict[str, str]
    created_at: datetime


@dataclass(frozen=True)
class ProjectChunk:
    """项目级块列表里的一块：块本身、问题数和当前文献名称。"""

    chunk: Chunk
    question_count: int
    literature_name: str | None


class ChunkRepository(Protocol):
    def replace_all(
        self, project_id: UUID, literature_id: UUID, chunks: Sequence[Chunk]
    ) -> list[Chunk]: ...

    def list(self, project_id: UUID, literature_id: UUID) -> list[Chunk]: ...

    def get(
        self, project_id: UUID, literature_id: UUID, chunk_id: UUID
    ) -> Chunk | None: ...

    def get_in_project(self, project_id: UUID, chunk_id: UUID) -> Chunk | None: ...

    def list_project(
        self, project_id: UUID, query: ChunkQuery, params: PageParams
    ) -> PageResult[ProjectChunk]: ...


def require_content(content: str) -> str:
    """Chunk content rule: required, blank-only rejected. Stored as given, not trimmed."""
    if content.strip() == "":
        raise InvalidContent()
    return content
