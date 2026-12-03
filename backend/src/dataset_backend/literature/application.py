from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid7

from dataset_backend.file.application import FileService
from dataset_backend.literature.domain import (
    Literature,
    LiteratureChange,
    LiteratureNotFound,
    LiteratureQuery,
    LiteratureRepository,
    UnsupportedOriginal,
    require_metadata,
    require_name,
)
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
        name: str,
        metadata: object,
        original_name: str,
        body: bytes,
        project_id: UUID | None = None,
    ) -> Literature:
        if project_id is not None:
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

    def list(self, query: LiteratureQuery) -> list[Literature]:
        return self._repository.list(query)

    def list_in_project(
        self, project_id: UUID, query: LiteratureQuery
    ) -> list[Literature]:
        self._projects.get(project_id)
        return self._repository.list_in_project(project_id, query)

    def get(self, literature_id: UUID) -> Literature:
        return self._require(self._repository.get(literature_id), literature_id)

    def get_in_project(self, project_id: UUID, literature_id: UUID) -> Literature:
        self._projects.get(project_id)
        found = self._repository.get_in_project(project_id, literature_id)
        return self._require(found, literature_id)

    def _require(self, found: Literature | None, literature_id: UUID) -> Literature:
        if found is None:
            raise LiteratureNotFound(literature_id)
        return found

    def update(self, literature_id: UUID, change: LiteratureChange) -> Literature:
        return self._apply(self.get(literature_id), change)

    def update_in_project(
        self, project_id: UUID, literature_id: UUID, change: LiteratureChange
    ) -> Literature:
        return self._apply(self.get_in_project(project_id, literature_id), change)

    def _apply(self, current: Literature, change: LiteratureChange) -> Literature:
        name = current.name if change.name is None else require_name(change.name)
        metadata = current.metadata if change.metadata is None else change.metadata
        if name == current.name and metadata == current.metadata:
            return current
        updated = replace(current, name=name, metadata=metadata, updated_at=datetime.now(UTC))
        self._repository.save(updated)
        return updated

    def delete(self, literature_id: UUID) -> None:
        self._remove(self.get(literature_id))

    def delete_in_project(self, project_id: UUID, literature_id: UUID) -> None:
        self._remove(self.get_in_project(project_id, literature_id))

    def _remove(self, literature: Literature) -> None:
        self._repository.delete(literature.id)
        self._files.delete(literature.original_id)


def media_type_for(filename: str) -> str:
    media_type = ORIGINAL_MEDIA_TYPES.get(Path(filename).suffix.lower())
    if media_type is None:
        raise UnsupportedOriginal(filename)
    return media_type
