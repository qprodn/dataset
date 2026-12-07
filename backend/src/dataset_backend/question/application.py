from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.chunk.domain import ChunkNotFound
from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.application import ProjectService
from dataset_backend.question.domain import (
    Question,
    QuestionNotFound,
    QuestionQuery,
    QuestionRepository,
    QuestionView,
    require_question_text,
)


class QuestionService:
    def __init__(
        self, repository: QuestionRepository, projects: ProjectService
    ) -> None:
        self._repository = repository
        self._projects = projects

    def list(
        self, project_id: UUID, query: QuestionQuery, params: PageParams
    ) -> PageResult[QuestionView]:
        self._projects.get(project_id)
        return self._repository.list(project_id, query, params)

    def create(self, project_id: UUID, chunk_id: UUID, text: str) -> QuestionView:
        self._projects.get(project_id)
        if not self._repository.chunk_exists(project_id, chunk_id):
            raise ChunkNotFound(chunk_id)
        question = Question(
            id=uuid7(),
            project_id=project_id,
            chunk_id=chunk_id,
            text=require_question_text(text),
            ga_pair_id=None,
            created_at=datetime.now(UTC),
        )
        self._repository.add(question)
        return self._view(project_id, question.id)

    def update(self, project_id: UUID, question_id: UUID, text: str) -> QuestionView:
        self._projects.get(project_id)
        current = self._repository.get(project_id, question_id)
        if current is None:
            raise QuestionNotFound(question_id)
        updated = replace(current, text=require_question_text(text))
        if updated != current:
            self._repository.update_text(updated)
        return self._view(project_id, question_id)

    def delete(self, project_id: UUID, question_id: UUID) -> None:
        self._projects.get(project_id)
        if self._repository.get(project_id, question_id) is None:
            raise QuestionNotFound(question_id)
        self._repository.delete(project_id, question_id)

    def _view(self, project_id: UUID, question_id: UUID) -> QuestionView:
        view = self._repository.view(project_id, question_id)
        if view is None:
            raise QuestionNotFound(question_id)
        return view
