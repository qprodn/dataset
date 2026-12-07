from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from dataset_backend.pagination import PageParams, PageResult


class QuestionNotFound(Exception):
    def __init__(self, question_id: UUID) -> None:
        self.question_id = question_id
        super().__init__(f"question {question_id} was not found")


class InvalidQuestionText(Exception):
    def __init__(self) -> None:
        super().__init__("text is required")


@dataclass(frozen=True)
class Question:
    id: UUID
    project_id: UUID
    chunk_id: UUID
    text: str
    ga_pair_id: UUID | None
    created_at: datetime


@dataclass(frozen=True)
class GaPairSummary:
    id: UUID
    genre_title: str
    audience_title: str


@dataclass(frozen=True)
class QuestionView:
    """列表和单条响应要的全部内容：问题、所属 GA 对和来源名称。"""

    question: Question
    ga_pair: GaPairSummary | None
    source_name: str
    literature_name: str | None


@dataclass(frozen=True)
class QuestionQuery:
    literature_id: UUID | None = None
    chunk_id: UUID | None = None
    text: str | None = None


class QuestionRepository(Protocol):
    def add(self, question: Question) -> None: ...

    def get(self, project_id: UUID, question_id: UUID) -> Question | None: ...

    def view(self, project_id: UUID, question_id: UUID) -> QuestionView | None: ...

    def list(
        self, project_id: UUID, query: QuestionQuery, params: PageParams
    ) -> PageResult[QuestionView]: ...

    def update_text(self, question: Question) -> None: ...

    def delete(self, project_id: UUID, question_id: UUID) -> None: ...

    def chunk_exists(self, project_id: UUID, chunk_id: UUID) -> bool: ...


def require_question_text(text: str) -> str:
    """Question text is required; ends are trimmed because every response is read."""
    cleaned = text.strip()
    if cleaned == "":
        raise InvalidQuestionText()
    return cleaned
