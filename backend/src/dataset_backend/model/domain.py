from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


class ModelNotFound(Exception):
    def __init__(self, model_id: UUID) -> None:
        self.model_id = model_id
        super().__init__(f"model {model_id} was not found")


class InvalidModelField(Exception):
    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(f"{field} is required")


@dataclass(frozen=True)
class ProjectModel:
    id: UUID
    project_id: UUID
    name: str
    base_url: str
    api_key: str
    model_name: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ModelChange:
    name: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    model_name: str | None = None


class ModelRepository(Protocol):
    def add(self, model: ProjectModel) -> None: ...

    def list(self, project_id: UUID) -> list[ProjectModel]: ...

    def get(self, project_id: UUID, model_id: UUID) -> ProjectModel | None: ...

    def save(self, model: ProjectModel) -> None: ...

    def delete(self, project_id: UUID, model_id: UUID) -> None: ...

    def count(self, project_id: UUID) -> int: ...


def require_model_text(value: str, field: str) -> str:
    """Model fields are required, ends trimmed. Stored trimmed."""
    cleaned = value.strip()
    if cleaned == "":
        raise InvalidModelField(field)
    return cleaned
