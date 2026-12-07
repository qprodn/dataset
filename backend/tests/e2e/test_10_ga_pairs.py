"""GA 对的手写管理：整组替换、启停和删除；不调模型。

「追加」和覆盖重生成要用模型，放在 test_20_generation_opt_in.py 里，只在配了
E2E_MODEL_* 时跑。这里先确认手写路径和落库结果。
"""

from collections.abc import Sequence
from typing import Any

from .client import describe
from .storage import Storage
from .workspace import Case, Json, Workspace


def _pair(
    genre_title: str,
    audience_title: str,
    *,
    genre_desc: str = "",
    audience_desc: str = "",
    is_active: bool = True,
) -> dict[str, object]:
    return {
        "genre_title": genre_title,
        "genre_desc": genre_desc,
        "audience_title": audience_title,
        "audience_desc": audience_desc,
        "is_active": is_active,
    }


def _put(
    workspace: Workspace,
    literature_id: str,
    pairs: Sequence[dict[str, object]],
) -> Any:
    return workspace.api.put(workspace.ga_pairs_path(literature_id), json={"pairs": list(pairs)})


def _listed(workspace: Workspace, literature_id: str) -> list[Json]:
    return workspace.api.expect(
        workspace.api.get(workspace.ga_pairs_path(literature_id)), 200
    ).json()


def test_ga_pairs_can_be_replaced_toggled_and_deleted(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]

    created = _put(
        workspace,
        literature_id,
        [
            _pair("培训材料", "新员工", genre_desc="讲操作", audience_desc="刚入厂"),
            _pair("考试", "持证人员"),
            _pair("案例分析", "工程师", is_active=False),
        ],
    )
    workspace.api.expect(created, 200)
    first_group = created.json()
    assert [item["pair_number"] for item in first_group] == [1, 2, 3]
    assert [item["genre_title"] for item in first_group] == [
        "培训材料",
        "考试",
        "案例分析",
    ]
    assert first_group[0]["genre_desc"] == "讲操作"
    assert first_group[0]["audience_desc"] == "刚入厂"
    assert [item["is_active"] for item in first_group] == [True, True, False]
    assert all(item["project_id"] == workspace.project_id for item in first_group)
    assert all(item["literature_id"] == literature_id for item in first_group)
    assert _listed(workspace, literature_id) == first_group

    if optional_storage is not None:
        rows = optional_storage.ga_pair_rows(literature_id)
        assert [(row.pair_number, row.genre_title, row.is_active) for row in rows] == [
            (1, "培训材料", True),
            (2, "考试", True),
            (3, "案例分析", False),
        ]

    replaced = _put(
        workspace,
        literature_id,
        [
            _pair("新体裁一", "新受众一", genre_desc="新体裁描述一"),
            _pair("新体裁二", "新受众二", is_active=False),
        ],
    )
    workspace.api.expect(replaced, 200)
    second_group = replaced.json()
    assert [item["pair_number"] for item in second_group] == [1, 2]
    assert [item["genre_title"] for item in second_group] == ["新体裁一", "新体裁二"]
    assert second_group[0]["genre_desc"] == "新体裁描述一"
    assert second_group[1]["is_active"] is False
    assert set(item["id"] for item in second_group).isdisjoint(
        item["id"] for item in first_group
    )
    assert _listed(workspace, literature_id) == second_group

    toggled = workspace.api.patch(
        workspace.ga_pair_path(literature_id, second_group[0]["id"]),
        json={"is_active": False},
    )
    workspace.api.expect(toggled, 200)
    assert toggled.json()["is_active"] is False
    assert [item["is_active"] for item in _listed(workspace, literature_id)] == [
        False,
        False,
    ]

    bad_patch = workspace.api.patch(
        workspace.ga_pair_path(literature_id, second_group[0]["id"]),
        json={"is_active": False, "genre_title": "不能改"},
    )
    assert bad_patch.status_code == 422, describe(bad_patch)
    assert isinstance(bad_patch.json()["detail"], list)

    deleted = workspace.api.delete(
        workspace.ga_pair_path(literature_id, second_group[1]["id"])
    )
    workspace.api.expect(deleted, 204)
    remaining = _listed(workspace, literature_id)
    assert [item["id"] for item in remaining] == [second_group[0]["id"]]
    assert [item["pair_number"] for item in remaining] == [1]
    assert remaining[0]["is_active"] is False

    if optional_storage is not None:
        rows = optional_storage.ga_pair_rows(literature_id)
        assert [(row.id, row.pair_number) for row in rows] == [
            (second_group[0]["id"], 1)
        ]
        assert rows[0].is_active is False

    again = workspace.api.delete(
        workspace.ga_pair_path(literature_id, second_group[1]["id"])
    )
    assert again.status_code == 404, describe(again)
    assert again.json() == {
        "detail": f"ga pair {second_group[1]['id']} was not found"
    }

    cleared = _put(workspace, literature_id, [])
    workspace.api.expect(cleared, 200)
    assert cleared.json() == []
    assert _listed(workspace, literature_id) == []
    if optional_storage is not None:
        assert optional_storage.ga_pair_rows(literature_id) == []


def test_ga_pair_titles_are_required(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]

    blank_genre = _put(workspace, literature_id, [_pair("   ", "新员工")])
    blank_audience = _put(workspace, literature_id, [_pair("培训材料", "  ")])

    assert blank_genre.status_code == 422, describe(blank_genre)
    assert blank_genre.json() == {"detail": "genre_title is required"}
    assert blank_audience.status_code == 422, describe(blank_audience)
    assert blank_audience.json() == {"detail": "audience_title is required"}
    assert _listed(workspace, literature_id) == []
