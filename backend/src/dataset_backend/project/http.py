from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from dataset_backend.names import InvalidName
from dataset_backend.project.application import ProjectService
from dataset_backend.project.domain import Project, ProjectNotFound


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


def project_router(service: ProjectService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.post("", status_code=201)
    def create(project: ProjectCreate) -> dict[str, object]:
        try:
            created = service.create(project.name)
        except InvalidName as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(created)

    @router.get("")
    def list_projects() -> list[dict[str, object]]:
        return [_json(project) for project in service.list()]

    @router.get("/{project_id}")
    def get_project(project_id: UUID) -> dict[str, object]:
        try:
            project = service.get(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(project)

    return router


def _json(project: Project) -> dict[str, object]:
    return {
        "id": str(project.id),
        "name": project.name,
        "created_at": project.created_at.isoformat(),
        "literature_count": project.literature_count,
    }
