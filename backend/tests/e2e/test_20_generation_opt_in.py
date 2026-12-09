"""真正调模型的生成用例：opt-in，只有 E2E_MODEL_* 都配了才跑。

覆盖 AI 生成 GA 对（追加 5 对、覆盖重生成 5 对）和单块问题生成（没有启用对时调一次、
有一个启用对时只调这一对）。GA 整组替换后问题保留、`ga_pair_id` 置空也在这里核对，
因为只有生成出来的问题才会带 GA 归属。
"""

import pytest

from .config import E2EConfig, ModelConfig
from .storage import Storage
from .workspace import Case, Json, Workspace

_GENERATION_TIMEOUT = 180.0


@pytest.fixture(scope="session")
def model_config(e2e_config: E2EConfig) -> ModelConfig:
    config = e2e_config.model
    if config is None:
        pytest.skip(e2e_config.model_skip_reason)
    return config


@pytest.fixture
def real_model(case: Case, workspace: Workspace, model_config: ModelConfig) -> Json:
    """用 E2E_MODEL_* 建一条模型并选中；密钥只在这里出现。"""
    model = case.model(
        name=case.name("model"),
        base_url=model_config.base_url,
        api_key=model_config.api_key,
        model_name=model_config.model_name,
    )
    selected = workspace.api.put(
        workspace.selected_model_path, json={"model_id": model["id"]}
    )
    workspace.api.expect(selected, 200)
    assert selected.json()["selected_model_id"] == model["id"]
    return model


def _uploaded(workspace: Workspace, literature_id: str, content: str) -> Json:
    response = workspace.api.post(
        workspace.chunks_path(literature_id),
        json={"chunks": [{"content": content}]},
    )
    workspace.api.expect(response, 201)
    return response.json()[0]


def _put_pairs(
    workspace: Workspace, literature_id: str, pairs: list[dict[str, object]]
) -> list[Json]:
    response = workspace.api.put(
        workspace.ga_pairs_path(literature_id), json={"pairs": pairs}
    )
    workspace.api.expect(response, 200)
    return response.json()


def _pair(genre_title: str, audience_title: str, *, is_active: bool = True) -> dict[str, object]:
    return {
        "genre_title": genre_title,
        "genre_desc": f"{genre_title}的描述。",
        "audience_title": audience_title,
        "audience_desc": f"{audience_title}的描述。",
        "is_active": is_active,
    }


def test_ai_ga_pairs_append_five_and_overwrite_the_whole_group(
    case: Case,
    workspace: Workspace,
    real_model: Json,
    optional_storage: Storage | None,
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    _uploaded(
        workspace,
        literature_id,
        "给水泵启动前应检查进口压力，启动后运行 10 分钟无异音。",
    )
    assert _put_pairs(workspace, literature_id, []) == []

    first = workspace.api.post(
        workspace.ga_pairs_generate_path(literature_id), json={"mode": "append"}, timeout=_GENERATION_TIMEOUT
    )
    workspace.api.expect(first, 201)
    first_group = first.json()
    assert len(first_group) == 5
    assert [item["pair_number"] for item in first_group] == [1, 2, 3, 4, 5]
    assert all(item["genre_title"] for item in first_group)
    assert all(item["audience_title"] for item in first_group)
    assert all(item["is_active"] for item in first_group)
    if optional_storage is not None:
        assert [row.pair_number for row in optional_storage.ga_pair_rows(literature_id)] == [
            1, 2, 3, 4, 5
        ]

    second = workspace.api.post(
        workspace.ga_pairs_generate_path(literature_id), json={"mode": "append"}, timeout=_GENERATION_TIMEOUT
    )
    workspace.api.expect(second, 201)
    appended = second.json()
    assert len(appended) == 10
    assert [item["pair_number"] for item in appended] == list(range(1, 11))
    assert [item["id"] for item in appended[:5]] == [item["id"] for item in first_group]

    overwritten = workspace.api.post(
        workspace.ga_pairs_generate_path(literature_id), json={"mode": "overwrite"}, timeout=_GENERATION_TIMEOUT
    )
    workspace.api.expect(overwritten, 201)
    replaced = overwritten.json()
    assert len(replaced) == 5
    assert [item["pair_number"] for item in replaced] == [1, 2, 3, 4, 5]
    assert set(item["id"] for item in replaced).isdisjoint(
        item["id"] for item in appended
    )
    if optional_storage is not None:
        assert [row.id for row in optional_storage.ga_pair_rows(literature_id)] == [
            item["id"] for item in replaced
        ]


def test_question_generation_without_pairs_and_with_one_active_pair(
    case: Case,
    workspace: Workspace,
    real_model: Json,
    optional_storage: Storage | None,
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    chunk = _uploaded(
        workspace, literature_id, "给水泵启动前应检查进口压力，启动后运行 10 分钟无异音。"
    )
    _put_pairs(workspace, literature_id, [])

    pairless = workspace.api.post(
        workspace.questions_generate_path(chunk["id"]), json={"count": 2}, timeout=_GENERATION_TIMEOUT
    )
    workspace.api.expect(pairless, 201)
    body = pairless.json()
    assert body["pairs"] == []
    assert body["requested_count"] == 2
    assert body["created_count"] == len(body["questions"])
    assert body["created_count"] >= 1
    assert all(item["ga_pair"] is None for item in body["questions"])

    active = _pair("培训材料", "新员工")
    inactive = _pair("考试", "持证人员", is_active=False)
    pairs = _put_pairs(workspace, literature_id, [active, inactive])
    active_id = pairs[0]["id"]
    assert pairs[1]["is_active"] is False

    with_pair = workspace.api.post(
        workspace.questions_generate_path(chunk["id"]), json={"count": 2}, timeout=_GENERATION_TIMEOUT
    )
    workspace.api.expect(with_pair, 201)
    generated = with_pair.json()
    assert [status["ga_pair_id"] for status in generated["pairs"]] == [active_id]
    assert [status["ok"] for status in generated["pairs"]] == [True]
    assert generated["requested_count"] == 2
    assert generated["created_count"] == len(generated["questions"]) >= 1
    assert all(
        item["ga_pair"] is not None and item["ga_pair"]["id"] == active_id
        for item in generated["questions"]
    )

    if optional_storage is not None:
        rows = optional_storage.question_rows(literature_id)
        by_id = {row.id: row for row in rows}
        for item in body["questions"]:
            assert by_id[item["id"]].ga_pair_id is None
        for item in generated["questions"]:
            assert by_id[item["id"]].ga_pair_id == active_id

    # 整组替换 GA 对：问题不删，只把旧对的归属清空。
    replacement = _put_pairs(workspace, literature_id, [_pair("新体裁", "新受众")])
    assert len(replacement) == 1

    still_there = workspace.questions(literature_id=literature_id)
    assert set(item["id"] for item in still_there) == {
        item["id"] for item in [*body["questions"], *generated["questions"]]
    }
    assert all(item["ga_pair"] is None for item in still_there)
    if optional_storage is not None:
        for item in still_there:
            row = optional_storage.question_row(item["id"])
            assert row is not None
            assert row.ga_pair_id is None
