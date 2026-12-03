import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from dataset_backend.file.application import FileService
from dataset_backend.file.config import build_object_store
from dataset_backend.file.domain import ObjectStore
from dataset_backend.file.infrastructure import PostgresObjectRepository
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.http import literature_router, project_literature_router
from dataset_backend.literature.infrastructure import PostgresLiteratureRepository
from dataset_backend.project.application import ProjectService
from dataset_backend.project.http import project_router
from dataset_backend.project.infrastructure import PostgresProjectRepository
from dataset_backend.schema import apply_schema


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    apply_schema(app.state.database_url)
    yield


def create_app(database_url: str, object_store: ObjectStore) -> FastAPI:
    files = FileService(PostgresObjectRepository(database_url), object_store)
    project = ProjectService(PostgresProjectRepository(database_url))
    literature = LiteratureService(PostgresLiteratureRepository(database_url), files, project)
    app = FastAPI(title="dataset", lifespan=_lifespan)
    app.state.database_url = database_url
    app.include_router(literature_router(literature))
    app.include_router(project_literature_router(literature))
    app.include_router(project_router(project))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "postgresql://localhost/dataset")


app = create_app(_database_url(), build_object_store(os.environ))


def main() -> None:
    uvicorn.run("dataset_backend.main:app", host="127.0.0.1", port=8000)
