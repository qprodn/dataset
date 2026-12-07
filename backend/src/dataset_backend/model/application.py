from dataclasses import replace
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID, uuid7

from dataset_backend.llm.domain import LlmClientFactory
from dataset_backend.model.domain import (
    InvalidModelField,
    ModelChange,
    ModelNotFound,
    ModelRepository,
    ProjectModel,
    require_model_text,
)
from dataset_backend.project.application import ProjectService
from dataset_backend.project.domain import Project


CONNECTIVITY_PROMPT = "Reply with exactly OK."


class ModelService:
    def __init__(
        self,
        repository: ModelRepository,
        projects: ProjectService,
        llm_clients: LlmClientFactory,
    ) -> None:
        self._repository = repository
        self._projects = projects
        self._llm_clients = llm_clients

    def list(self, project_id: UUID) -> list[ProjectModel]:
        self._projects.get(project_id)
        return self._repository.list(project_id)

    def create(
        self,
        project_id: UUID,
        name: str,
        base_url: str,
        api_key: str,
        model_name: str,
    ) -> ProjectModel:
        self._projects.get(project_id)
        now = datetime.now(UTC)
        model = ProjectModel(
            id=uuid7(),
            project_id=project_id,
            name=require_model_text(name, "name"),
            base_url=require_model_text(base_url, "base_url"),
            api_key=require_model_text(api_key, "api_key"),
            model_name=require_model_text(model_name, "model_name"),
            created_at=now,
            updated_at=now,
        )
        self._repository.add(model)
        if self._repository.count(project_id) == 1:
            self._projects.set_selected_model(project_id, model.id)
        return model

    def update(
        self, project_id: UUID, model_id: UUID, change: ModelChange
    ) -> ProjectModel:
        self._projects.get(project_id)
        current = self._repository.get(project_id, model_id)
        if current is None:
            raise ModelNotFound(model_id)
        updated = replace(
            current,
            name=_changed(change.name, current.name, "name"),
            base_url=_changed(change.base_url, current.base_url, "base_url"),
            api_key=_changed_key(change.api_key, current.api_key),
            model_name=_changed(change.model_name, current.model_name, "model_name"),
        )
        if updated == current:
            return current
        updated = replace(updated, updated_at=datetime.now(UTC))
        self._repository.save(updated)
        return updated

    def delete(self, project_id: UUID, model_id: UUID) -> None:
        project = self._projects.get(project_id)
        current = self._repository.get(project_id, model_id)
        if current is None:
            raise ModelNotFound(model_id)
        self._repository.delete(project_id, model_id)
        if project.selected_model_id == model_id:
            self._projects.set_selected_model(project_id, None)

    def test_connection(self, project_id: UUID, model_id: UUID) -> float:
        """Send one smallest chat call; return how long it took in milliseconds."""
        self._projects.get(project_id)
        model = self._repository.get(project_id, model_id)
        if model is None:
            raise ModelNotFound(model_id)
        started = perf_counter()
        self._llm_clients.client_for(model).complete(CONNECTIVITY_PROMPT)
        return (perf_counter() - started) * 1000

    def select(self, project_id: UUID, model_id: UUID) -> Project:
        self._projects.get(project_id)
        if self._repository.get(project_id, model_id) is None:
            raise ModelNotFound(model_id)
        return self._projects.set_selected_model(project_id, model_id)


def _changed(value: str | None, current: str, field: str) -> str:
    if value is None:
        return current
    return require_model_text(value, field)


def _changed_key(value: str | None, current: str) -> str:
    """An empty key means keep the stored one; the key is never returned."""
    if value is None or value.strip() == "":
        return current
    return value.strip()
