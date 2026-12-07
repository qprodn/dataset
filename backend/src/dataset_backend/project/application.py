from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.names import require_name
from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.domain import (
    DEFAULT_QUESTION_LANGUAGE,
    Project,
    ProjectNotFound,
    ProjectRepository,
    ProjectSettings,
    require_question_language,
    require_question_prompt,
)
from dataset_backend.question.prompts import DEFAULT_QUESTION_PROMPT

_PROMPT_KEY = "question_prompt"
_LANGUAGE_KEY = "question_language"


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

    def set_selected_model(self, project_id: UUID, model_id: UUID | None) -> Project:
        self.get(project_id)
        self._repository.set_selected_model(project_id, model_id)
        return self.get(project_id)

    def get_settings(self, project_id: UUID) -> ProjectSettings:
        self.get(project_id)
        override = self._repository.get_setting(project_id, _PROMPT_KEY)
        language = self._repository.get_setting(project_id, _LANGUAGE_KEY)
        return ProjectSettings(
            question_prompt=DEFAULT_QUESTION_PROMPT if override is None else override,
            question_prompt_customized=override is not None,
            question_language=(
                DEFAULT_QUESTION_LANGUAGE if language is None else language
            ),
        )

    def update_settings(
        self,
        project_id: UUID,
        question_prompt: str | None,
        question_language: str | None,
    ) -> ProjectSettings:
        self.get(project_id)
        if question_prompt is not None:
            self._repository.set_setting(
                project_id,
                _PROMPT_KEY,
                require_question_prompt(question_prompt),
            )
        if question_language is not None:
            language = require_question_language(question_language)
            if language == DEFAULT_QUESTION_LANGUAGE:
                self._repository.delete_setting(project_id, _LANGUAGE_KEY)
            else:
                self._repository.set_setting(project_id, _LANGUAGE_KEY, language)
        return self.get_settings(project_id)

    def reset_question_prompt(self, project_id: UUID) -> None:
        self.get(project_id)
        self._repository.delete_setting(project_id, _PROMPT_KEY)
