from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
import tinypg

from fastapi.testclient import TestClient

from dataset_backend.file.application import FileService
from dataset_backend.file.infrastructure import LocalObjectStore, PostgresObjectRepository
from dataset_backend.main import create_app
from dataset_backend.schema import apply_schema


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    with tinypg.database() as uri:
        apply_schema(uri)
        yield uri


@pytest.fixture
def storage_root(tmp_path: Path) -> Path:
    root = tmp_path / "objects"
    root.mkdir()
    return root


@pytest.fixture
def file_service(database_url: str, storage_root: Path) -> Iterator[FileService]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "TRUNCATE file.stored_object, literature.literature, metadata.entry, project.project"
        )
    yield FileService(
        PostgresObjectRepository(database_url),
        LocalObjectStore(storage_root),
    )


@pytest.fixture
def client(database_url: str, storage_root: Path) -> Iterator[TestClient]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "TRUNCATE file.stored_object, literature.literature, metadata.entry, project.project"
        )
    with TestClient(create_app(database_url, LocalObjectStore(storage_root))) as test_client:
        yield test_client
