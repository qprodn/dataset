import json
import re
from dataclasses import dataclass
from datetime import datetime
from math import ceil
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


class InvalidQuestionCount(Exception):
    def __init__(self) -> None:
        super().__init__("count must be an integer between 1 and 50")


class QuestionGenerationFailed(Exception):
    """Every enabled pair failed; the HTTP layer maps it to 502 unless all timed out."""

    def __init__(self, detail: str, *, timed_out: bool) -> None:
        self.detail = detail
        self.timed_out = timed_out
        super().__init__(detail)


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
class GeneratedPairStatus:
    ga_pair_id: UUID | None
    ok: bool
    error: str | None


@dataclass(frozen=True)
class QuestionGeneration:
    questions: list[QuestionView]
    pairs: list[GeneratedPairStatus]
    requested_count: int
    created_count: int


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


def question_count(content: str, requested: object) -> int:
    """Explicit count must be an integer 1-50; the default grows with the text."""
    if requested is not None:
        if isinstance(requested, bool) or not isinstance(requested, int):
            raise InvalidQuestionCount()
        if requested < 1 or requested > 50:
            raise InvalidQuestionCount()
        return requested
    return min(50, max(1, ceil(len(content) / 240)))


_THINK_BLOCK = re.compile(r"<think\b[^>]*>.*?</think\b[^>]*>", re.I | re.S)
_CODE_FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.I | re.S)


def parse_generated_questions(output: str) -> list[str] | None:
    """Read the model output as a JSON string array.

    Returns None when the output is not a usable array (so the caller retries);
    otherwise trims items, drops non-strings, blanks and duplicates in order.
    """
    cleaned = _THINK_BLOCK.sub("", output).strip()
    fenced = _CODE_FENCE.search(cleaned)
    if fenced is not None:
        cleaned = fenced.group(1).strip()
    items = _json_array(cleaned)
    if items is None:
        return None
    questions: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            continue
        text = item.strip()
        if text == "" or text in seen:
            continue
        seen.add(text)
        questions.append(text)
    return questions or None


def _json_array(text: str) -> list[object] | None:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("[")
        end = text.rfind("]")
        if start == -1 or end <= start:
            return None
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, list) else None
