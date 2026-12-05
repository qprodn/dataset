from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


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
class Chunk:
    id: UUID
    project_id: UUID
    literature_id: UUID
    source_name: str
    content: str
    metadata: dict[str, str]
    created_at: datetime


class ChunkRepository(Protocol):
    def replace_all(
        self, project_id: UUID, literature_id: UUID, chunks: Sequence[Chunk]
    ) -> list[Chunk]: ...

    def list(self, project_id: UUID, literature_id: UUID) -> list[Chunk]: ...

    def get(
        self, project_id: UUID, literature_id: UUID, chunk_id: UUID
    ) -> Chunk | None: ...


def require_content(content: str) -> str:
    """Chunk content rule: required, blank-only rejected. Stored as given, not trimmed."""
    if content.strip() == "":
        raise InvalidContent()
    return content
