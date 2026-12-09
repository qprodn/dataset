from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from dataset_backend.pagination import PageParams, PageResult

QUESTION_LANGUAGES = ("source", "zh", "en")
DEFAULT_QUESTION_LANGUAGE = "source"


class ProjectNotFound(Exception):
    def __init__(self, project_id: UUID) -> None:
        self.project_id = project_id
        super().__init__(f"project {project_id} was not found")


class InvalidQuestionPrompt(Exception):
    def __init__(self) -> None:
        super().__init__("question prompt must contain {{text}} and {{count}}")


class InvalidQuestionLanguage(Exception):
    def __init__(self) -> None:
        super().__init__("question_language must be source, zh or en")


@dataclass(frozen=True)
class Project:
    id: UUID
    name: str
    created_at: datetime
    literature_count: int
    selected_model_id: UUID | None = None


@dataclass(frozen=True)
class ProjectSettings:
    question_prompt: str
    question_prompt_customized: bool
    question_language: str


class ProjectRepository(Protocol):
    def add(self, project: Project) -> None: ...

    def get(self, project_id: UUID) -> Project | None: ...

    def list(self, params: PageParams) -> PageResult[Project]: ...

    def set_selected_model(
        self, project_id: UUID, model_id: UUID | None
    ) -> None: ...

    def exists_including_deleted(self, project_id: UUID) -> bool: ...

    def soft_delete(self, project_id: UUID) -> None: ...

    def original_ids(self, project_id: UUID) -> list[UUID]: ...

    def hard_delete(self, project_id: UUID) -> None: ...

    def get_setting(self, project_id: UUID, key: str) -> str | None: ...

    def set_setting(self, project_id: UUID, key: str, value: str) -> None: ...

    def delete_setting(self, project_id: UUID, key: str) -> None: ...


def require_question_prompt(prompt: str) -> str:
    if "{{text}}" not in prompt or "{{count}}" not in prompt:
        raise InvalidQuestionPrompt()
    return prompt


def require_question_language(language: str) -> str:
    if language not in QUESTION_LANGUAGES:
        raise InvalidQuestionLanguage()
    return language
