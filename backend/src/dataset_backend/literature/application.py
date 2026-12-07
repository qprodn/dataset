from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid7

from dataset_backend.file.application import FileService
from dataset_backend.file.domain import StoredObject
from dataset_backend.literature.domain import (
    Literature,
    LiteratureChange,
    LiteratureNotFound,
    LiteratureQuery,
    LiteratureRepository,
    UnsupportedOriginal,
    require_metadata,
)
from dataset_backend.names import require_name
from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.application import ProjectService

ORIGINAL_MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
}


class LiteratureService:
    def __init__(
        self,
        repository: LiteratureRepository,
        files: FileService,
        projects: ProjectService,
    ) -> None:
        self._repository = repository
        self._files = files
        self._projects = projects

    def ingest(
        self,
        project_id: UUID,
        name: str,
        metadata: object,
        original_name: str,
        body: bytes,
    ) -> Literature:
        self._projects.get(project_id)
        cleaned_name = require_name(name)
        parsed_metadata = require_metadata(metadata)
        media_type = media_type_for(original_name)
        stored = self._files.store(
            original_name=original_name,
            media_type=media_type,
            body=body,
        )
        now = datetime.now(UTC)
        literature = Literature(
            id=uuid7(),
            project_id=project_id,
            name=cleaned_name,
            metadata=parsed_metadata,
            original_id=stored.id,
            created_at=now,
            updated_at=now,
        )
        try:
            self._repository.add(literature)
        except Exception:
            self._files.delete(stored.id)
            raise
        return literature

    def list(
        self, project_id: UUID, query: LiteratureQuery, params: PageParams
    ) -> PageResult[Literature]:
        self._projects.get(project_id)
        return self._repository.list(project_id, query, params)

    def get(self, project_id: UUID, literature_id: UUID) -> Literature:
        self._projects.get(project_id)
        literature = self._repository.get(project_id, literature_id)
        if literature is None:
            raise LiteratureNotFound(literature_id)
        return literature

    def open_original(
        self, project_id: UUID, literature_id: UUID
    ) -> tuple[StoredObject, BinaryIO]:
        literature = self.get(project_id, literature_id)
        return self._files.open(literature.original_id)

    def update(
        self, project_id: UUID, literature_id: UUID, change: LiteratureChange
    ) -> Literature:
        current = self.get(project_id, literature_id)
        name = current.name if change.name is None else require_name(change.name)
        metadata = current.metadata if change.metadata is None else change.metadata
        if name == current.name and metadata == current.metadata:
            return current
        updated = replace(current, name=name, metadata=metadata, updated_at=datetime.now(UTC))
        self._repository.save(updated)
        return updated

    def delete(
        self, project_id: UUID, literature_id: UUID, *, keep_chunks: bool = False
    ) -> None:
        literature = self.get(project_id, literature_id)
        if keep_chunks:
            self._repository.delete(project_id, literature.id)
        else:
            self._repository.delete_with_chunks(project_id, literature.id)
        self._files.delete(literature.original_id)


def media_type_for(filename: str) -> str:
    media_type = ORIGINAL_MEDIA_TYPES.get(Path(filename).suffix.lower())
    if media_type is None:
        raise UnsupportedOriginal(filename)
    return media_type
