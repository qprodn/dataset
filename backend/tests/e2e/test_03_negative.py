"""反例：线上拒绝不合规的请求时，状态码和响应的形状和约定一致，被拒绝的导入不留下任何东西。

业务校验的 detail 原文逐字比对；框架校验的 detail 只断言是数组和出错的位置，不比对英文文案。
"""

import httpx
import pytest

from .checks import ids
from .client import describe
from .workspace import Case, Workspace, items_on_all_pages

MISSING = "00000000-0000-7000-8000-000000000001"
_TXT = ("a.txt", b"x", "text/plain")


def _locs(response: httpx.Response) -> list[tuple[str | int, ...]]:
    """框架校验没过时 detail 是数组，取出每一项出错的位置。"""
    detail = response.json()["detail"]
    assert isinstance(detail, list), describe(response)
    return [tuple(item["loc"]) for item in detail]


def _listing(workspace: Workspace) -> tuple[list[str], int]:
    """测试项目里现有的文献编号和篇数，被拒绝的请求前后要一样。"""
    return ids(workspace.search_all()), workspace.literature_count()


def test_a_missing_project_is_not_found(workspace: Workspace) -> None:
    response = workspace.api.get(f"/projects/{MISSING}")

    assert response.status_code == 404, describe(response)
    assert response.json() == {"detail": f"project {MISSING} was not found"}


def test_listing_and_importing_under_a_missing_project_are_not_found(
    workspace: Workspace,
) -> None:
    path = f"/projects/{MISSING}/literature"
    expected = {"detail": f"project {MISSING} was not found"}

    listed = workspace.api.get(path)
    imported = workspace.api.post(path, data={"name": "e2e-never"}, files={"original": _TXT})

    for response in (listed, imported):
        assert response.status_code == 404, describe(response)
        assert response.json() == expected


def test_a_missing_literature_is_not_found(workspace: Workspace) -> None:
    expected = {"detail": f"literature {MISSING} was not found"}

    responses = [
        workspace.get(MISSING),
        workspace.patch(MISSING, {"name": "e2e-never"}),
        workspace.delete(MISSING),
        workspace.api.get(workspace.original_path(MISSING)),
    ]

    for response in responses:
        assert response.status_code == 404, describe(response)
        assert response.json() == expected


def test_a_real_literature_under_a_missing_project_does_not_exist(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a", {"年份": "2021"})
    base = f"/projects/{MISSING}/literature/{imported['id']}"
    expected = {"detail": f"project {MISSING} was not found"}

    responses = [
        workspace.api.get(base),
        workspace.api.patch(base, json={"name": "e2e-never"}),
        workspace.api.delete(base),
        workspace.api.get(f"{base}/original"),
    ]

    for response in responses:
        assert response.status_code == 404, describe(response)
        assert response.json() == expected
    assert workspace.detail(imported["id"]) == imported


def test_a_blank_project_name_is_rejected_and_adds_no_project(workspace: Workspace) -> None:
    api = workspace.api
    before = ids(items_on_all_pages(api, "/projects"))

    response = api.post("/projects", json={"name": "   "})

    assert response.status_code == 422, describe(response)
    assert response.json() == {"detail": "name is required"}
    assert ids(items_on_all_pages(api, "/projects")) == before


@pytest.mark.parametrize(
    ("name", "filename", "metadata", "detail"),
    [
        pytest.param(" ", "a.txt", "{}", "name is required", id="blank-name"),
        pytest.param(None, "photo.png", "{}", "original type is not accepted", id="png"),
        pytest.param(None, "README", "{}", "original type is not accepted", id="no-suffix"),
        pytest.param(
            None, "a.txt", '{"年份": 2021}', "metadata must be an object of strings", id="number"
        ),
        pytest.param(
            None, "a.txt", '["年份"]', "metadata must be an object of strings", id="array"
        ),
        pytest.param(None, "a.txt", "not-json", "metadata must be json", id="not-json"),
    ],
)
def test_a_rejected_import_leaves_nothing_behind(
    case: Case,
    workspace: Workspace,
    name: str | None,
    filename: str,
    metadata: str,
    detail: str,
) -> None:
    before = _listing(workspace)

    response = case.import_literature(name or case.name(), filename, b"x", metadata)

    assert response.status_code == 422, describe(response)
    assert response.json() == {"detail": detail}
    assert _listing(workspace) == before


def test_import_without_the_file_field_is_rejected(workspace: Workspace) -> None:
    before = _listing(workspace)

    response = workspace.api.post(
        workspace.literature_path, data={"name": "e2e-never"}, files={"other": _TXT}
    )

    assert response.status_code == 422, describe(response)
    assert ("body", "original") in _locs(response)
    assert _listing(workspace) == before


def test_import_without_the_name_field_is_rejected(workspace: Workspace) -> None:
    before = _listing(workspace)

    response = workspace.api.post(workspace.literature_path, files={"original": _TXT})

    assert response.status_code == 422, describe(response)
    assert ("body", "name") in _locs(response)
    assert _listing(workspace) == before


@pytest.mark.parametrize(
    ("changes", "detail"),
    [
        pytest.param({"name": "   "}, "name is required", id="blank-name"),
        pytest.param({"name": None}, "name is required", id="null-name"),
        pytest.param(
            {"metadata": None},
            "metadata must be an object of strings",
            id="null-metadata",
        ),
        pytest.param(
            {"metadata": {"年份": 2021}}, "metadata must be an object of strings", id="number"
        ),
        pytest.param({"metadata": ["年份"]}, "metadata must be an object of strings", id="array"),
        pytest.param({"other": "x"}, None, id="unknown-key"),
    ],
)
def test_a_rejected_patch_keeps_the_literature(
    case: Case, workspace: Workspace, changes: dict[str, object], detail: str | None
) -> None:
    imported = case.imported(case.name(), "a.txt", b"x", {"年份": "2021"})

    response = workspace.patch(imported["id"], changes)

    assert response.status_code == 422, describe(response)
    if detail is None:
        assert ("body", "other") in _locs(response)
    else:
        assert response.json() == {"detail": detail}
    assert workspace.detail(imported["id"]) == imported


@pytest.mark.parametrize(
    "params",
    [
        pytest.param(
            [("metadata_key", "年份"), ("metadata_key", "来源"), ("metadata_value", "2021")],
            id="counts-differ",
        ),
        pytest.param([("metadata_key", "年份")], id="only-key"),
        pytest.param([("metadata_value", "2021")], id="only-value"),
        pytest.param([("metadata_key", "年份"), ("metadata_value", "   ")], id="blank-value"),
    ],
)
def test_an_unfit_metadata_condition_is_rejected(
    workspace: Workspace, params: list[tuple[str, str]]
) -> None:
    response = workspace.api.get(workspace.literature_path, params=params)

    assert response.status_code == 422, describe(response)
    assert response.json() == {"detail": "metadata key and value must both be set"}


def test_a_path_id_that_is_not_a_uuid_is_rejected(workspace: Workspace) -> None:
    project = workspace.project_id
    bad = "not-a-uuid"
    requests = [
        ("GET", f"/projects/{bad}", "project_id"),
        ("GET", f"/projects/{bad}/literature", "project_id"),
        ("GET", f"/projects/{project}/literature/{bad}", "literature_id"),
        ("PATCH", f"/projects/{project}/literature/{bad}", "literature_id"),
        ("DELETE", f"/projects/{project}/literature/{bad}", "literature_id"),
        ("GET", f"/projects/{project}/literature/{bad}/original", "literature_id"),
    ]

    for method, path, parameter in requests:
        body = {"name": "e2e-never"} if method == "PATCH" else None
        response = workspace.api.request(method, path, json=body)

        assert response.status_code == 422, describe(response)
        assert ("path", parameter) in _locs(response), describe(response)


def test_a_wrong_method_is_not_allowed(workspace: Workspace) -> None:
    response = workspace.api.request(
        "PUT", workspace.one_path(MISSING), json={"name": "e2e-never"}
    )

    assert response.status_code == 405, describe(response)
    # 框架每个方法一条路由，405 的 Allow 只列第一条匹配路由的方法（本地和线上都是 GET），
    # 所以只断言头存在、不含这次发的方法，不要求列全。
    assert "allow" in response.headers, describe(response)
    allowed = {method.strip() for method in response.headers["allow"].split(",")}
    assert allowed - {""}, describe(response)
    assert "PUT" not in allowed, describe(response)


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        pytest.param({}, ("body", "name"), id="missing-name"),
        pytest.param({"name": 1}, ("body", "name"), id="name-not-a-string"),
        pytest.param(
            {"name": "e2e-never", "extra": 1}, ("body", "extra"), id="unknown-key"
        ),
    ],
)
def test_a_project_create_that_fails_validation_adds_nothing(
    workspace: Workspace, body: dict[str, object], loc: tuple[str, ...]
) -> None:
    before = ids(items_on_all_pages(workspace.api, "/projects"))

    response = workspace.api.post("/projects", json=body)

    assert response.status_code == 422, describe(response)
    assert loc in _locs(response)
    assert ids(items_on_all_pages(workspace.api, "/projects")) == before


def test_a_non_boolean_keep_chunks_is_rejected(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")

    response = workspace.api.delete(
        workspace.one_path(imported["id"]), params={"keep_chunks": "maybe"}
    )

    assert response.status_code == 422, describe(response)
    assert ("query", "keep_chunks") in _locs(response)
    assert workspace.detail(imported["id"]) == imported


def test_a_chunk_path_id_that_is_not_a_uuid_is_rejected(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    literature_id = imported["id"]
    project_id = workspace.project_id
    bad = "not-a-uuid"
    body = {"chunks": [{"content": "一块。"}]}

    requests = [
        (
            "POST",
            f"/projects/{bad}/literature/{literature_id}/chunks",
            body,
            ("path", "project_id"),
        ),
        (
            "POST",
            f"/projects/{project_id}/literature/{bad}/chunks",
            body,
            ("path", "literature_id"),
        ),
        (
            "GET",
            f"/projects/{bad}/literature/{literature_id}/chunks",
            None,
            ("path", "project_id"),
        ),
        (
            "GET",
            f"/projects/{project_id}/literature/{bad}/chunks",
            None,
            ("path", "literature_id"),
        ),
        (
            "GET",
            f"/projects/{project_id}/literature/{literature_id}/chunks/{bad}",
            None,
            ("path", "chunk_id"),
        ),
    ]

    for method, path, payload, loc in requests:
        response = workspace.api.request(method, path, json=payload)

        assert response.status_code == 422, describe(response)
        assert loc in _locs(response), describe(response)
    assert workspace.api.get(workspace.chunks_path(literature_id)).json() == []


@pytest.mark.parametrize(
    ("body", "loc"),
    [
        pytest.param({}, ("body", "chunks"), id="missing-chunks"),
        pytest.param({"chunks": "一块。"}, ("body", "chunks"), id="chunks-not-an-array"),
        pytest.param(
            {"chunks": [{}]}, ("body", "chunks", 0, "content"), id="missing-content"
        ),
        pytest.param(
            {"chunks": [{"content": 1}]},
            ("body", "chunks", 0, "content"),
            id="content-not-a-string",
        ),
        pytest.param(
            {"chunks": [{"content": "一块。", "extra": 1}]},
            ("body", "chunks", 0, "extra"),
            id="chunk-unknown-key",
        ),
        pytest.param(
            {"chunks": [{"content": "一块。"}], "extra": 1},
            ("body", "extra"),
            id="body-unknown-key",
        ),
    ],
)
def test_a_malformed_chunk_batch_is_rejected_and_keeps_the_old_batch(
    case: Case,
    workspace: Workspace,
    body: dict[str, object],
    loc: tuple[str | int, ...],
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    old = workspace.api.expect(
        workspace.api.post(
            workspace.chunks_path(imported["id"]),
            json={"chunks": [{"content": "旧的一块。"}]},
        ),
        201,
    ).json()

    response = workspace.api.post(workspace.chunks_path(imported["id"]), json=body)

    assert response.status_code == 422, describe(response)
    assert loc in _locs(response), describe(response)
    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(imported["id"])), 200
    ).json()
    assert listed == old


def test_import_checks_the_documented_order(
    case: Case, workspace: Workspace
) -> None:
    before = workspace.literature_count()
    png = ("photo.png", b"x", "application/octet-stream")

    not_json = case.import_literature(" ", "photo.png", b"x", "not-json")
    assert not_json.status_code == 422, describe(not_json)
    assert not_json.json() == {"detail": "metadata must be json"}

    missing_project = workspace.api.post(
        f"/projects/{MISSING}/literature",
        data={"name": " ", "metadata": "{}"},
        files={"original": png},
    )
    assert missing_project.status_code == 404, describe(missing_project)
    assert missing_project.json() == {"detail": f"project {MISSING} was not found"}

    blank_name = case.import_literature(" ", "photo.png", b"x", '{"年份": 2021}')
    assert blank_name.status_code == 422, describe(blank_name)
    assert blank_name.json() == {"detail": "name is required"}

    bad_metadata = case.import_literature(
        case.name(), "photo.png", b"x", '{"年份": 2021}'
    )
    assert bad_metadata.status_code == 422, describe(bad_metadata)
    assert bad_metadata.json() == {"detail": "metadata must be an object of strings"}

    bad_type = case.import_literature(case.name(), "photo.png", b"x", "{}")
    assert bad_type.status_code == 422, describe(bad_type)
    assert bad_type.json() == {"detail": "original type is not accepted"}

    assert workspace.literature_count() == before


def test_a_literature_is_invisible_under_another_real_project(
    case: Case, workspace: Workspace, another_project_id: str
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a", {"年份": "2021"})
    base = f"/projects/{another_project_id}/literature/{imported['id']}"
    expected = {"detail": f"literature {imported['id']} was not found"}

    responses = [
        workspace.api.get(base),
        workspace.api.patch(base, json={"name": "e2e-never"}),
        workspace.api.delete(base),
        workspace.api.get(f"{base}/original"),
        workspace.api.get(f"{base}/chunks"),
        workspace.api.post(
            f"{base}/chunks", json={"chunks": [{"content": "一块。"}]}
        ),
    ]

    for response in responses:
        assert response.status_code == 404, describe(response)
        assert response.json() == expected
    # 跨项目访问既看不到也改不动、删不掉。
    assert workspace.detail(imported["id"]) == imported
