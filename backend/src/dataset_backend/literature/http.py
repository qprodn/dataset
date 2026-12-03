import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict

from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.domain import (
    InvalidLiteratureQuery,
    InvalidMetadata,
    InvalidName,
    Literature,
    LiteratureChange,
    LiteratureNotFound,
    UnsupportedOriginal,
    literature_query,
    require_metadata,
    require_name,
)
from dataset_backend.project.domain import ProjectNotFound


class LiteraturePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    metadata: object | None = None


def literature_router(service: LiteratureService) -> APIRouter:
    router = APIRouter(prefix="/literature")

    @router.post("", status_code=201)
    def ingest(
        name: str = Form(),
        metadata: str = Form("{}"),
        original: UploadFile = File(),
    ) -> dict[str, object]:
        try:
            parsed_metadata = json.loads(metadata)
            filename = original.filename or ""
            literature = service.ingest(
                name=name,
                metadata=parsed_metadata,
                original_name=filename,
                body=original.file.read(),
            )
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail="metadata must be json") from error
        except (InvalidName, InvalidMetadata, UnsupportedOriginal) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.get("")
    def list_literature(
        name: str | None = None,
        metadata_key: Annotated[list[str], Query()] = [],
        metadata_value: Annotated[list[str], Query()] = [],
        metadata_has: Annotated[list[str], Query()] = [],
    ) -> list[dict[str, object]]:
        try:
            query = literature_query(name, metadata_key, metadata_value, metadata_has)
        except InvalidLiteratureQuery as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return [_json(literature) for literature in service.list(query)]

    @router.get("/{literature_id}")
    def get_literature(literature_id: UUID) -> dict[str, object]:
        try:
            literature = service.get(literature_id)
        except LiteratureNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(literature)

    @router.patch("/{literature_id}")
    def update_literature(literature_id: UUID, patch: LiteraturePatch) -> dict[str, object]:
        try:
            change = _change(patch)
            literature = service.update(literature_id, change)
        except LiteratureNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.delete("/{literature_id}", status_code=204)
    def delete_literature(literature_id: UUID) -> None:
        try:
            service.delete(literature_id)
        except LiteratureNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    return router


def project_literature_router(service: LiteratureService) -> APIRouter:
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
                name=name,
                metadata=parsed_metadata,
                original_name=filename,
                body=original.file.read(),
                project_id=project_id,
            )
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail="metadata must be json") from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata, UnsupportedOriginal) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _project_json(literature)

    @router.get("/{project_id}/literature")
    def list_project_literature(
        project_id: UUID,
        name: str | None = None,
        metadata_key: Annotated[list[str], Query()] = [],
        metadata_value: Annotated[list[str], Query()] = [],
        metadata_has: Annotated[list[str], Query()] = [],
    ) -> list[dict[str, object]]:
        try:
            query = literature_query(name, metadata_key, metadata_value, metadata_has)
            literature = service.list_in_project(project_id, query)
        except InvalidLiteratureQuery as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [_project_json(item) for item in literature]

    @router.get("/{project_id}/literature/{literature_id}")
    def get_project_literature(
        project_id: UUID, literature_id: UUID
    ) -> dict[str, object]:
        try:
            literature = service.get_in_project(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _project_json(literature)

    @router.patch("/{project_id}/literature/{literature_id}")
    def update_project_literature(
        project_id: UUID, literature_id: UUID, patch: LiteraturePatch
    ) -> dict[str, object]:
        try:
            change = _change(patch)
            literature = service.update_in_project(project_id, literature_id, change)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _project_json(literature)

    @router.delete("/{project_id}/literature/{literature_id}", status_code=204)
    def delete_project_literature(project_id: UUID, literature_id: UUID) -> None:
        try:
            service.delete_in_project(project_id, literature_id)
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
        "name": literature.name,
        "metadata": literature.metadata,
        "original_id": str(literature.original_id),
        "created_at": literature.created_at.isoformat(),
        "updated_at": literature.updated_at.isoformat(),
    }


def _project_json(literature: Literature) -> dict[str, object]:
    return {**_json(literature), "project_id": str(literature.project_id)}
