"""入口：接口只有 /dataset/api 一个入口，/dataset/projects/... 只服务页面。

入口地址去掉末尾的 /api 就是站点的 /dataset。
"""

from collections.abc import Iterator

import httpx
import pytest

from .client import Api, describe
from .workspace import Workspace


@pytest.fixture(scope="module")
def site(api: Api) -> Iterator[Api]:
    assert api.base_url.endswith("/api"), f"DATASET_API_URL 应该以 /api 结尾：{api.base_url}"
    client = Api(api.base_url.removesuffix("/api"))
    try:
        yield client
    finally:
        client.close()


def _is_page(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return (
        response.status_code == 200
        and content_type.startswith("text/html")
        and "<html" in response.text.lower()
    )


@pytest.mark.parametrize("accept", ["application/json", "*/*"])
def test_projects_paths_without_a_page_accept_return_the_page(
    site: Api, workspace: Workspace, accept: str
) -> None:
    paths = ["/projects", f"/projects/{workspace.project_id}/literature"]

    for path in paths:
        response = site.get(path, headers={"Accept": accept})

        assert _is_page(response), describe(response)


def test_projects_with_a_page_accept_returns_the_page(site: Api) -> None:
    response = site.get("/projects", headers={"Accept": "text/html"})

    assert _is_page(response), describe(response)


def test_health_docs_and_openapi_stay_at_the_site_root(site: Api) -> None:
    health = site.get("/health")
    assert health.status_code == 200, describe(health)
    assert health.json() == {"status": "ok"}

    docs = site.get("/docs")
    assert docs.status_code == 200, describe(docs)
    assert "swagger" in docs.text.lower(), describe(docs)

    openapi = site.get("/openapi.json")
    assert openapi.status_code == 200, describe(openapi)
    assert "paths" in openapi.json()
