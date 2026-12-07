"""分页：项目列表和文献检索的默认页、每页条数、总数、超页、越界，以及项目详情的字段。

两个列表接口用同一套分页约定。文献检索的用例都带一个本次运行独有的 metadata 条件，
不受测试项目里别的文献影响；项目列表只能读，不能为了测试新建或删除项目。
"""

from datetime import timedelta

import httpx
import pytest

from .checks import ids, when
from .client import describe
from .workspace import (
    TEST_PROJECT_NAME,
    Case,
    Json,
    Workspace,
    items_on_all_pages,
)


def _locs(response: httpx.Response) -> list[tuple[str | int, ...]]:
    """框架校验没过时 detail 是数组，取出每一项出错的位置。"""
    detail = response.json()["detail"]
    assert isinstance(detail, list), describe(response)
    return [tuple(item["loc"]) for item in detail]


def _tagged(case: Case, count: int) -> tuple[str, list[Json]]:
    """建 count 篇带同一个本次运行独有 metadata 的文献。"""
    tag = case.name("page")
    created = [
        case.imported(
            case.name(f"page-{index}"), "a.txt", b"a", {"批次": tag}
        )
        for index in range(count)
    ]
    return tag, created


def _search_page(
    workspace: Workspace,
    tag: str,
    *,
    page: int | None = None,
    page_size: int | None = None,
) -> Json:
    params: list[tuple[str, str]] = [
        ("metadata_key", "批次"),
        ("metadata_value", tag),
    ]
    if page is not None:
        params.append(("page", str(page)))
    if page_size is not None:
        params.append(("page_size", str(page_size)))
    return workspace.api.expect(
        workspace.api.get(workspace.literature_path, params=params), 200
    ).json()


def test_project_detail_has_every_field(workspace: Workspace) -> None:
    project = workspace.api.expect(
        workspace.api.get(f"/projects/{workspace.project_id}"), 200
    ).json()

    assert set(project) == {
        "id",
        "name",
        "created_at",
        "literature_count",
        "selected_model_id",
    }
    assert project["id"] == workspace.project_id
    assert project["name"] == TEST_PROJECT_NAME
    assert when(project["created_at"]).utcoffset() == timedelta(0)
    assert isinstance(project["literature_count"], int)


def test_project_list_returns_the_first_page_by_default(workspace: Workspace) -> None:
    page = workspace.api.expect(workspace.api.get("/projects"), 200).json()

    assert page["page"] == 1
    assert page["page_size"] == 20
    assert isinstance(page["total"], int)
    assert 1 <= len(page["items"]) <= 20
    assert page["total"] >= len(page["items"])
    for item in page["items"]:
        assert set(item) == {
            "id",
            "name",
            "created_at",
            "literature_count",
            "selected_model_id",
        }
    assert ids(page["items"]) == sorted(ids(page["items"]), reverse=True)


def test_project_list_page_size_can_be_set_between_1_and_100(
    workspace: Workspace,
) -> None:
    one = workspace.api.expect(
        workspace.api.get("/projects", params={"page_size": 1}), 200
    ).json()
    everything = workspace.api.expect(
        workspace.api.get("/projects", params={"page_size": 100}), 200
    ).json()

    assert one["page"] == 1
    assert one["page_size"] == 1
    assert len(one["items"]) == 1
    assert everything["page"] == 1
    assert everything["page_size"] == 100
    assert len(everything["items"]) == min(everything["total"], 100)
    # 只核对这一页确实是那一整页里最新的几条；线上可能同时有人新建项目。
    assert ids(one["items"])[0] in ids(everything["items"])


def test_project_list_page_beyond_the_end_is_empty(workspace: Workspace) -> None:
    page = workspace.api.expect(
        workspace.api.get("/projects", params={"page": 9999}), 200
    ).json()

    assert page["items"] == []
    assert page["page"] == 9999
    assert page["page_size"] == 20
    assert isinstance(page["total"], int)


def test_project_list_pages_through_all_projects(workspace: Workspace) -> None:
    everything = items_on_all_pages(workspace.api, "/projects")
    page_size = 2
    collected: list[Json] = []
    page = 1
    while True:
        result = workspace.api.expect(
            workspace.api.get(
                "/projects", params={"page": page, "page_size": page_size}
            ),
            200,
        ).json()

        assert result["page"] == page
        assert result["page_size"] == page_size
        collected.extend(result["items"])
        if page * page_size >= result["total"]:
            break
        page += 1

    # 每一页拼起来，不重不漏地等于一次取全的量，顺序按 id 倒序。
    assert ids(collected) == ids(everything)


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        pytest.param({"page": 0}, "page must be at least 1", id="page-zero"),
        pytest.param({"page": -1}, "page must be at least 1", id="page-negative"),
        pytest.param(
            {"page_size": 0},
            "page_size must be between 1 and 100",
            id="size-zero",
        ),
        pytest.param(
            {"page_size": 101},
            "page_size must be between 1 and 100",
            id="size-too-big",
        ),
    ],
)
def test_project_list_rejects_invalid_pagination(
    workspace: Workspace, params: dict[str, int], detail: str
) -> None:
    response = workspace.api.get("/projects", params=params)

    assert response.status_code == 422, describe(response)
    assert response.json() == {"detail": detail}


def test_project_list_rejects_a_page_that_is_not_an_integer(
    workspace: Workspace,
) -> None:
    response = workspace.api.get("/projects", params={"page": "第一页"})

    assert response.status_code == 422, describe(response)
    assert ("query", "page") in _locs(response)


def test_literature_search_returns_the_first_page_by_default(
    case: Case, workspace: Workspace
) -> None:
    tag, created = _tagged(case, 3)

    page = _search_page(workspace, tag)

    assert page["page"] == 1
    assert page["page_size"] == 20
    assert page["total"] == 3
    assert ids(page["items"]) == sorted(
        (item["id"] for item in created), reverse=True
    )


def test_literature_search_pages_through_every_match(
    case: Case, workspace: Workspace
) -> None:
    tag, created = _tagged(case, 5)
    expected = sorted((item["id"] for item in created), reverse=True)

    pages = [
        _search_page(workspace, tag, page=number, page_size=2)
        for number in (1, 2, 3)
    ]

    for number, page in enumerate(pages, start=1):
        assert page["page"] == number
        assert page["page_size"] == 2
        assert page["total"] == 5
    # 把每一页拼起来，不重不漏，顺序按 id 倒序。
    assert [item["id"] for page in pages for item in page["items"]] == expected
    assert [len(page["items"]) for page in pages] == [2, 2, 1]


def test_literature_search_page_beyond_the_end_is_empty(
    case: Case, workspace: Workspace
) -> None:
    tag, _ = _tagged(case, 2)

    page = _search_page(workspace, tag, page=3, page_size=2)

    assert page["items"] == []
    assert page["total"] == 2
    assert page["page"] == 3
    assert page["page_size"] == 2


def test_literature_search_page_size_can_be_set_between_1_and_100(
    case: Case, workspace: Workspace
) -> None:
    tag, _ = _tagged(case, 3)

    one = _search_page(workspace, tag, page_size=1)
    everything = _search_page(workspace, tag, page_size=100)

    assert one["page_size"] == 1
    assert len(one["items"]) == 1
    assert everything["page_size"] == 100
    assert len(everything["items"]) == 3
    assert everything["total"] == 3


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        pytest.param({"page": 0}, "page must be at least 1", id="page-zero"),
        pytest.param({"page": -1}, "page must be at least 1", id="page-negative"),
        pytest.param(
            {"page_size": 0},
            "page_size must be between 1 and 100",
            id="size-zero",
        ),
        pytest.param(
            {"page_size": 101},
            "page_size must be between 1 and 100",
            id="size-too-big",
        ),
    ],
)
def test_literature_search_rejects_invalid_pagination(
    workspace: Workspace, params: dict[str, int], detail: str
) -> None:
    response = workspace.api.get(workspace.literature_path, params=params)

    assert response.status_code == 422, describe(response)
    assert response.json() == {"detail": detail}


def test_literature_search_rejects_a_page_that_is_not_an_integer(
    workspace: Workspace,
) -> None:
    response = workspace.api.get(
        workspace.literature_path, params={"page": "第一页"}
    )

    assert response.status_code == 422, describe(response)
    assert ("query", "page") in _locs(response)
