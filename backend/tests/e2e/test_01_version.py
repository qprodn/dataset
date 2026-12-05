"""健康检查和版本检查：线上跑的是不是仓库里这份代码。不一致就先别看别的用例，多半是忘了部署。"""

from pathlib import Path
from typing import Any

import pytest

from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.main import create_app

from .client import Api
from .config import E2EConfig

_METHODS = {"get", "put", "post", "delete", "patch", "options", "head", "trace"}


def _routes(openapi: dict[str, Any]) -> set[str]:
    return {
        f"{method.upper()} {path}"
        for path, operations in openapi["paths"].items()
        for method in operations
        if method in _METHODS
    }


def _repository_openapi() -> dict[str, Any]:
    """仓库里应用工厂生成的接口清单。工厂只记下数据库地址，生成清单不连数据库。"""
    app = create_app("postgresql://unused.invalid/unused", LocalObjectStore(Path("unused")))
    return app.openapi()


@pytest.fixture(scope="module")
def online_openapi(api: Api) -> dict[str, Any]:
    return api.expect(api.get("/openapi.json"), 200).json()


def test_health_is_ok(api: Api) -> None:
    response = api.expect(api.get("/health"), 200)

    assert response.json() == {"status": "ok"}


def test_online_routes_are_the_ones_in_the_repository(online_openapi: dict[str, Any]) -> None:
    online = _routes(online_openapi)
    repository = _routes(_repository_openapi())

    differences = [f"线上没有：{route}" for route in sorted(repository - online)]
    differences += [f"线上多出：{route}" for route in sorted(online - repository)]
    assert not differences, "线上的接口和仓库里的不一样，先确认这份代码已经部署：\n" + "\n".join(differences)


def test_online_servers_is_the_path_of_the_entry_url(
    online_openapi: dict[str, Any], e2e_config: E2EConfig
) -> None:
    servers = [server["url"] for server in online_openapi.get("servers", [])]
    # 入口地址没有路径部分时，线上的接口清单里就没有 servers。
    expected = [e2e_config.api_path] if e2e_config.api_path else []

    assert servers == expected, (
        f"servers 应该是入口地址的路径部分 {expected}，线上是 {servers}"
    )
