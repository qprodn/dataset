from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.names import require_name
from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.domain import (
    Project,
    ProjectNotFound,
    ProjectRepository,
)


class ProjectService:
    def __init__(self, repository: ProjectRepository) -> None:
        self._repository = repository

    def create(self, name: str) -> Project:
        now = datetime.now(UTC)
        project = Project(
            id=uuid7(),
            name=require_name(name),
            created_at=now,
            literature_count=0,
        )
        self._repository.add(project)
        return project

    def list(self, params: PageParams) -> PageResult[Project]:
        return self._repository.list(params)

    def get(self, project_id: UUID) -> Project:
        project = self._repository.get(project_id)
        if project is None:
            raise ProjectNotFound(project_id)
        return project
