from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.chunk.domain import (
    Chunk,
    ChunkNotFound,
    ChunkRepository,
    EmptyChunks,
    NewChunk,
    require_content,
)
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.domain import require_metadata


class ChunkService:
    def __init__(
        self, repository: ChunkRepository, literature: LiteratureService
    ) -> None:
        self._repository = repository
        self._literature = literature

    def upload(
        self, project_id: UUID, literature_id: UUID, items: Sequence[NewChunk]
    ) -> list[Chunk]:
        literature = self._literature.get(project_id, literature_id)
        if not items:
            raise EmptyChunks()
        now = datetime.now(UTC)
        chunks = [
            Chunk(
                id=uuid7(),
                project_id=project_id,
                literature_id=literature_id,
                source_name=literature.name,
                content=require_content(item.content),
                metadata=require_metadata(item.metadata),
                created_at=now,
            )
            for item in items
        ]
        self._repository.replace_all(project_id, literature_id, chunks)
        return sorted(chunks, key=lambda chunk: chunk.id)

    def list(self, project_id: UUID, literature_id: UUID) -> list[Chunk]:
        self._literature.get(project_id, literature_id)
        return self._repository.list(project_id, literature_id)

    def get(self, project_id: UUID, literature_id: UUID, chunk_id: UUID) -> Chunk:
        self._literature.get(project_id, literature_id)
        chunk = self._repository.get(project_id, literature_id, chunk_id)
        if chunk is None:
            raise ChunkNotFound(chunk_id)
        return chunk
