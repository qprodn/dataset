from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class ProjectNotFound(Exception):
    def __init__(self, project_id: UUID) -> None:
        self.project_id = project_id
        super().__init__(f"project {project_id} was not found")


class InvalidName(Exception):
    def __init__(self) -> None:
        super().__init__("name is required")


@dataclass(frozen=True)
class Project:
    id: UUID
    name: str
    created_at: datetime
    literature_count: int


class ProjectRepository(Protocol):
    def add(self, project: Project) -> None: ...

    def get(self, project_id: UUID) -> Project | None: ...

    def list(self) -> list[Project]: ...


def require_name(name: str) -> str:
    cleaned = name.strip()
    if cleaned == "":
        raise InvalidName()
    return cleaned
