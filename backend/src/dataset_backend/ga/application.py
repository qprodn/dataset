from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID, uuid7

from dataset_backend.chunk.application import ChunkService
from dataset_backend.ga.domain import (
    GaPair,
    GaPairInput,
    GaPairNotFound,
    GaPairRepository,
    LiteratureHasNoChunks,
    ModelNotSelected,
    complete_generated_pairs,
    parse_generated_pairs,
    require_pair_input,
)
from dataset_backend.ga.prompts import build_ga_prompt, fallback_pairs
from dataset_backend.literature.application import LiteratureService
from dataset_backend.llm.domain import LlmClientFactory
from dataset_backend.model.domain import ModelRepository
from dataset_backend.project.application import ProjectService

MAX_PROMPT_CHARS = 50_000


class GaPairService:
    def __init__(
        self,
        repository: GaPairRepository,
        literature: LiteratureService,
        chunks: ChunkService,
        projects: ProjectService,
        models: ModelRepository,
        llm_clients: LlmClientFactory,
    ) -> None:
        self._repository = repository
        self._literature = literature
        self._chunks = chunks
        self._projects = projects
        self._models = models
        self._llm_clients = llm_clients

    def list(self, project_id: UUID, literature_id: UUID) -> list[GaPair]:
        self._literature.get(project_id, literature_id)
        return self._repository.list(project_id, literature_id)

    def replace_all(
        self, project_id: UUID, literature_id: UUID, inputs: Sequence[GaPairInput]
    ) -> list[GaPair]:
        self._literature.get(project_id, literature_id)
        now = datetime.now(UTC)
        pairs = [
            _new_pair(project_id, literature_id, index, require_pair_input(item), now)
            for index, item in enumerate(inputs, start=1)
        ]
        return self._repository.replace_all(project_id, literature_id, pairs)

    def generate(
        self, project_id: UUID, literature_id: UUID, mode: str
    ) -> list[GaPair]:
        self._literature.get(project_id, literature_id)
        chunks = self._chunks.list(project_id, literature_id)
        if not chunks:
            raise LiteratureHasNoChunks()
        project = self._projects.get(project_id)
        if project.selected_model_id is None:
            raise ModelNotSelected()
        model = self._models.get(project_id, project.selected_model_id)
        if model is None:
            raise ModelNotSelected()
        settings = self._projects.get_settings(project_id)
        source = "".join(chunk.content for chunk in chunks)[:MAX_PROMPT_CHARS]
        prompt = build_ga_prompt(source, settings.question_language)
        output = self._llm_clients.client_for(model).complete(prompt)
        completed = complete_generated_pairs(
            parse_generated_pairs(output),
            fallback_pairs(settings.question_language),
        )
        now = datetime.now(UTC)
        pairs = [
            _new_pair(project_id, literature_id, index, item, now)
            for index, item in enumerate(completed, start=1)
        ]
        if mode == "append":
            return self._repository.append(project_id, literature_id, pairs)
        return self._repository.replace_all(project_id, literature_id, pairs)

    def set_active(
        self,
        project_id: UUID,
        literature_id: UUID,
        ga_pair_id: UUID,
        is_active: bool,
    ) -> GaPair:
        self._literature.get(project_id, literature_id)
        updated = self._repository.set_active(
            project_id, literature_id, ga_pair_id, is_active
        )
        if updated is None:
            raise GaPairNotFound(ga_pair_id)
        return updated

    def delete(
        self, project_id: UUID, literature_id: UUID, ga_pair_id: UUID
    ) -> None:
        self._literature.get(project_id, literature_id)
        if not self._repository.delete(project_id, literature_id, ga_pair_id):
            raise GaPairNotFound(ga_pair_id)


def _new_pair(
    project_id: UUID,
    literature_id: UUID,
    pair_number: int,
    item: GaPairInput,
    now: datetime,
) -> GaPair:
    return GaPair(
        id=uuid7(),
        project_id=project_id,
        literature_id=literature_id,
        pair_number=pair_number,
        genre_title=item.genre_title,
        genre_desc=item.genre_desc,
        audience_title=item.audience_title,
        audience_desc=item.audience_desc,
        is_active=item.is_active,
        created_at=now,
        updated_at=now,
    )
