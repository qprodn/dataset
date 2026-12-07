from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.chunk.domain import Chunk, ChunkNotFound, ChunkRepository
from dataset_backend.ga.domain import (
    GaPair,
    GaPairRepository,
    ModelNotSelected,
)
from dataset_backend.llm.domain import (
    LlmClient,
    LlmClientFactory,
    LlmError,
    LlmTimeout,
)
from dataset_backend.model.domain import ModelRepository
from dataset_backend.pagination import PageParams, PageResult
from dataset_backend.project.application import ProjectService
from dataset_backend.question.domain import (
    GeneratedPairStatus,
    Question,
    QuestionGeneration,
    QuestionGenerationFailed,
    QuestionNotFound,
    QuestionQuery,
    QuestionRepository,
    QuestionView,
    parse_generated_questions,
    question_count,
    require_question_text,
)
from dataset_backend.question.prompts import build_question_prompt

_UNUSABLE_OUTPUT = "model output is not a JSON string array"


class QuestionService:
    def __init__(
        self,
        repository: QuestionRepository,
        projects: ProjectService,
        chunks: ChunkRepository,
        ga_pairs: GaPairRepository,
        models: ModelRepository,
        llm_clients: LlmClientFactory,
    ) -> None:
        self._repository = repository
        self._projects = projects
        self._chunks = chunks
        self._ga_pairs = ga_pairs
        self._models = models
        self._llm_clients = llm_clients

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

    def generate(
        self, project_id: UUID, chunk_id: UUID, requested_count: object
    ) -> QuestionGeneration:
        project = self._projects.get(project_id)
        chunk = self._chunks.get_in_project(project_id, chunk_id)
        if chunk is None:
            raise ChunkNotFound(chunk_id)
        if project.selected_model_id is None:
            raise ModelNotSelected()
        model = self._models.get(project_id, project.selected_model_id)
        if model is None:
            raise ModelNotSelected()
        count = question_count(chunk.content, requested_count)
        settings = self._projects.get_settings(project_id)
        pairs = self._ga_pairs.list_active(project_id, chunk.literature_id)
        units: list[GaPair | None] = list(pairs) if pairs else [None]
        client = self._llm_clients.client_for(model)

        views: list[QuestionView] = []
        statuses: list[GeneratedPairStatus] = []
        errors: list[LlmError] = []
        details: list[str] = []
        for pair in units:
            prompt = build_question_prompt(
                settings.question_prompt,
                chunk.content,
                count,
                settings.question_language,
                pair,
            )
            try:
                texts = self._complete(client, prompt)
            except LlmError as error:
                errors.append(error)
                details.append(str(error))
                statuses.append(_failed(pair, str(error)))
                continue
            if texts is None:
                details.append(_UNUSABLE_OUTPUT)
                statuses.append(_failed(pair, _UNUSABLE_OUTPUT))
                continue
            for text in texts[:count]:
                views.append(self._add(project_id, chunk, pair, text))
            statuses.append(GeneratedPairStatus(_pair_id(pair), True, None))

        if not views:
            timed_out = len(errors) == len(units) and all(
                isinstance(error, LlmTimeout) for error in errors
            )
            detail = details[0] if details else _UNUSABLE_OUTPUT
            raise QuestionGenerationFailed(detail, timed_out=timed_out)
        return QuestionGeneration(
            questions=views,
            pairs=statuses if pairs else [],
            requested_count=count * len(units),
            created_count=len(views),
        )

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

    def _complete(self, client: LlmClient, prompt: str) -> list[str] | None:
        """Parse once, retry the same prompt once only when parsing failed."""
        parsed = parse_generated_questions(client.complete(prompt))
        if parsed is not None:
            return parsed
        return parse_generated_questions(client.complete(prompt))

    def _add(
        self, project_id: UUID, chunk: Chunk, pair: GaPair | None, text: str
    ) -> QuestionView:
        question = Question(
            id=uuid7(),
            project_id=project_id,
            chunk_id=chunk.id,
            text=text,
            ga_pair_id=_pair_id(pair),
            created_at=datetime.now(UTC),
        )
        self._repository.add(question)
        return self._view(project_id, question.id)

    def _view(self, project_id: UUID, question_id: UUID) -> QuestionView:
        view = self._repository.view(project_id, question_id)
        if view is None:
            raise QuestionNotFound(question_id)
        return view


def _pair_id(pair: GaPair | None) -> UUID | None:
    return None if pair is None else pair.id


def _failed(pair: GaPair | None, error: str) -> GeneratedPairStatus:
    return GeneratedPairStatus(_pair_id(pair), False, error)
