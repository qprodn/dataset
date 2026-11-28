import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from dataset_backend.file.application import FileService
from dataset_backend.file.infrastructure import LocalObjectStore, PostgresObjectRepository
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.http import literature_router
from dataset_backend.literature.infrastructure import PostgresLiteratureRepository
from dataset_backend.schema import apply_schema


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    apply_schema(app.state.database_url)
    yield


def create_app(database_url: str, storage_root: Path) -> FastAPI:
    files = FileService(PostgresObjectRepository(database_url), LocalObjectStore(storage_root))
    literature = LiteratureService(PostgresLiteratureRepository(database_url), files)
    app = FastAPI(title="dataset", lifespan=_lifespan)
    app.state.database_url = database_url
    app.include_router(literature_router(literature))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "postgresql://localhost/dataset")


def _storage_root() -> Path:
    return Path(os.environ.get("FILE_STORAGE_ROOT", "data/objects"))


app = create_app(_database_url(), _storage_root())


def main() -> None:
    uvicorn.run("dataset_backend.main:app", host="127.0.0.1", port=8000)
