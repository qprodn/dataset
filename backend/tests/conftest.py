import os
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

_E2E_DIR = Path(__file__).resolve().parent / "e2e"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--e2e",
        action="store_true",
        default=False,
        help="收集并运行 tests/e2e：通过 HTTP 调用已部署的服务，需要环境变量 DATASET_API_URL。",
    )


def pytest_configure(config: pytest.Config) -> None:
    if not config.getoption("--e2e"):
        return
    if not os.environ.get("DATASET_API_URL", "").strip():
        raise pytest.UsageError(
            "--e2e 需要环境变量 DATASET_API_URL（接口入口，例如 http://<主机>/dataset/api）。"
            "在后端目录下用 uv run --env-file .env.e2e pytest --e2e tests/e2e 带上本机环境文件。"
        )
    # 没有存储配置的直查存储、默认跳过的两个用例，跳过的原因要打印出来。
    chars: str = config.option.reportchars
    if not set(chars) & set("sAa"):
        config.option.reportchars = chars + "s"


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """默认的运行（uv run pytest）不进 tests/e2e，加 --e2e 才收集。"""
    if collection_path.resolve() == _E2E_DIR and not config.getoption("--e2e"):
        return True
    return None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """tests/e2e 下的用例都带 e2e 标记。

    显式给出 tests/e2e 的路径时 pytest 不走上面那个钩子，所以没加 --e2e 时在这里把它们剔掉，
    免得不小心就对着线上跑起来。
    """
    e2e_items = [item for item in items if _E2E_DIR in item.path.resolve().parents]
    for item in e2e_items:
        item.add_marker(pytest.mark.e2e)
    if e2e_items and not config.getoption("--e2e"):
        config.hook.pytest_deselected(items=e2e_items)
        items[:] = [item for item in items if item not in e2e_items]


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
            "TRUNCATE chunk.chunk, file.stored_object, literature.ga_pair,"
            " literature.literature, metadata.entry, project.model, project.project,"
            " project.setting, question.question"
        )
    yield FileService(
        PostgresObjectRepository(database_url),
        LocalObjectStore(storage_root),
    )


@pytest.fixture
def client(database_url: str, storage_root: Path) -> Iterator[TestClient]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "TRUNCATE chunk.chunk, file.stored_object, literature.ga_pair,"
            " literature.literature, metadata.entry, project.model, project.project,"
            " project.setting, question.question"
        )
    with TestClient(create_app(database_url, LocalObjectStore(storage_root))) as test_client:
        yield test_client
