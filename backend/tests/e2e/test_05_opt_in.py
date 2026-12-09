"""默认跳过的两个用例：平时不跑，显式打开才跑。

E2E_SLOW=1：确认线上的 200MB 请求体上限真的生效，要在公网传 200MB 以上的数据，要好几分钟。
E2E_CREATE_PROJECT=1：确认「新建项目」在线上可用，跑完用 `force_del=true` 彻底删掉它。
"""

from collections.abc import Iterator

import pytest

from .checks import ids
from .client import describe
from .config import E2EConfig
from .storage import Storage
from .workspace import Workspace, items_on_all_pages

_MEBIBYTE = 1024 * 1024
# 线上的上限是 200MB。传 201 MiB，不管按 10 的幂还是 2 的幂算都略超过。
_OVER_THE_LIMIT = 201 * _MEBIBYTE
_BOUNDARY = "e2e-over-the-limit"


@pytest.fixture
def slow(e2e_config: E2EConfig) -> None:
    if not e2e_config.slow:
        pytest.skip(
            "超过 200MB 上限的用例要在公网传 200MB 以上的数据，要好几分钟，默认跳过；"
            "设环境变量 E2E_SLOW=1 打开。"
        )


@pytest.fixture
def create_project(e2e_config: E2EConfig) -> None:
    if not e2e_config.create_project:
        pytest.skip(
            "新建项目的用例会临时建一个项目，默认跳过；"
            "设环境变量 E2E_CREATE_PROJECT=1 打开。跑完会用 force_del=true 彻底删掉它。"
        )


def _multipart(name: str, filename: str, size: int) -> tuple[Iterator[bytes], int]:
    """边生成边发的 multipart 请求体，内存里只有一块。返回请求体和它的总字节数。"""
    head = (
        f"--{_BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="name"\r\n\r\n'
        f"{name}\r\n"
        f"--{_BOUNDARY}\r\n"
        f'Content-Disposition: form-data; name="original"; filename="{filename}"\r\n'
        "Content-Type: text/plain\r\n\r\n"
    ).encode()
    tail = f"\r\n--{_BOUNDARY}--\r\n".encode()
    block = bytes(_MEBIBYTE)

    def body() -> Iterator[bytes]:
        yield head
        remaining = size
        while remaining > 0:
            chunk = block if remaining >= len(block) else block[:remaining]
            yield chunk
            remaining -= len(chunk)
        yield tail

    return body(), len(head) + size + len(tail)


def test_a_body_over_the_limit_is_refused_at_the_entry(
    slow: None, workspace: Workspace, optional_storage: Storage | None
) -> None:
    before = (ids(workspace.search_all()), workspace.literature_count())
    snapshot = (
        optional_storage.snapshot(workspace.project_id)
        if optional_storage is not None
        else None
    )
    body, length = _multipart(workspace.name("over-the-limit"), "big.txt", _OVER_THE_LIMIT)

    response = workspace.api.post(
        workspace.literature_path,
        content=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={_BOUNDARY}",
            "Content-Length": str(length),
        },
        size_bytes=length,
    )

    assert response.status_code == 413, describe(response)
    content_type = response.headers.get("content-type", "")
    assert not content_type.startswith("application/json"), describe(response)
    assert (ids(workspace.search_all()), workspace.literature_count()) == before
    if optional_storage is not None:
        assert optional_storage.snapshot(workspace.project_id) == snapshot


def test_create_project_works_and_literature_can_be_imported_and_deleted_in_it(
    create_project: None, workspace: Workspace
) -> None:
    api = workspace.api
    name = workspace.name("create-project")

    created = api.expect(api.post("/projects", json={"name": name}), 201).json()

    assert created["name"] == name
    assert created["literature_count"] == 0
    project_id = created["id"]
    assert api.expect(api.get(f"/projects/{project_id}"), 200).json() == created
    listed = items_on_all_pages(api, "/projects")
    assert [item for item in listed if item["id"] == project_id] == [created]

    inside = Workspace(api, project_id, workspace.run_id)
    response = inside.import_literature(inside.name("inside"), "a.txt", b"a")
    imported = api.expect(response, 201).json()
    assert inside.literature_count() == 1
    inside.deleted(imported["id"])
    assert inside.literature_count() == 0

    # 清理用彻底删除：普通删除只把项目藏起来，临时项目会在库里越积越多。
    deleted = api.delete(f"/projects/{project_id}?force_del=true")
    api.expect(deleted, 204)
    api.expect(api.get(f"/projects/{project_id}"), 404)
    remaining = items_on_all_pages(api, "/projects")
    assert [item for item in remaining if item["id"] == project_id] == []
