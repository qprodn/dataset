import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict

from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.domain import (
    InvalidLiteratureQuery,
    InvalidMetadata,
    Literature,
    LiteratureChange,
    LiteratureNotFound,
    UnsupportedOriginal,
    literature_query,
    require_metadata,
)
from dataset_backend.names import InvalidName, require_name
from dataset_backend.project.domain import ProjectNotFound


class LiteraturePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    metadata: object | None = None


def literature_router(service: LiteratureService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.post("/{project_id}/literature", status_code=201)
    def import_literature(
        project_id: UUID,
        name: str = Form(),
        metadata: str = Form("{}"),
        original: UploadFile = File(),
    ) -> dict[str, object]:
        try:
            parsed_metadata = json.loads(metadata)
            filename = original.filename or ""
            literature = service.ingest(
                project_id=project_id,
                name=name,
                metadata=parsed_metadata,
                original_name=filename,
                body=original.file.read(),
            )
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail="metadata must be json") from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata, UnsupportedOriginal) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.get("/{project_id}/literature")
    def list_literature(
        project_id: UUID,
        name: str | None = None,
        metadata_key: Annotated[list[str], Query()] = [],
        metadata_value: Annotated[list[str], Query()] = [],
        metadata_has: Annotated[list[str], Query()] = [],
    ) -> list[dict[str, object]]:
        try:
            query = literature_query(name, metadata_key, metadata_value, metadata_has)
            literature = service.list(project_id, query)
        except InvalidLiteratureQuery as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [_json(item) for item in literature]

    @router.get("/{project_id}/literature/{literature_id}")
    def get_literature(project_id: UUID, literature_id: UUID) -> dict[str, object]:
        try:
            literature = service.get(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(literature)

    @router.patch("/{project_id}/literature/{literature_id}")
    def update_literature(
        project_id: UUID, literature_id: UUID, patch: LiteraturePatch
    ) -> dict[str, object]:
        try:
            change = _change(patch)
            literature = service.update(project_id, literature_id, change)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.delete("/{project_id}/literature/{literature_id}", status_code=204)
    def delete_literature(project_id: UUID, literature_id: UUID) -> None:
        try:
            service.delete(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    return router


def _change(patch: LiteraturePatch) -> LiteratureChange:
    name: str | None = None
    metadata: dict[str, str] | None = None
    if "name" in patch.model_fields_set:
        if patch.name is None:
            raise InvalidName()
        name = require_name(patch.name)
    if "metadata" in patch.model_fields_set:
        metadata = require_metadata(patch.metadata)
    return LiteratureChange(name=name, metadata=metadata)


def _json(literature: Literature) -> dict[str, object]:
    return {
        "id": str(literature.id),
        "project_id": str(literature.project_id),
        "name": literature.name,
        "metadata": literature.metadata,
        "original_id": str(literature.original_id),
        "created_at": literature.created_at.isoformat(),
        "updated_at": literature.updated_at.isoformat(),
    }
