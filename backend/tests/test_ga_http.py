import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.llm.domain import (
    LlmClient,
    LlmClientFactory,
    LlmRejected,
    LlmTimeout,
    LlmUpstreamError,
)
from dataset_backend.main import create_app
from dataset_backend.model.domain import ProjectModel

_MODEL = {
    "name": "本地模型",
    "base_url": "http://localhost:11434/v1",
    "api_key": "sk-only-in-config",
    "model_name": "qwen2.5",
}

_ZH_FALLBACK_TITLES = ["学术研究", "教育指南", "专业手册", "科普文章", "技术文档"]
_EN_FALLBACK_TITLES = [
    "Academic Research",
    "Educational Guide",
    "Professional Handbook",
    "Popular Science Article",
    "Technical Documentation",
]


class FakeClient:
    def __init__(self, results: list[str | Exception]) -> None:
        self.results = results
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeFactory:
    def __init__(self, client: FakeClient) -> None:
        self.client = client
        self.models: list[ProjectModel] = []

    def client_for(self, model: ProjectModel) -> LlmClient:
        self.models.append(model)
        return self.client


def _app_with_fake(
    database_url: str, storage_root: Path, fake: FakeClient
) -> TestClient:
    factory: LlmClientFactory = FakeFactory(fake)
    return TestClient(
        create_app(database_url, LocalObjectStore(storage_root), factory)
    )


def _project(client: TestClient, name: str = "电厂规程问答") -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201
    project_id: str = created.json()["id"]
    return project_id


def _literature(client: TestClient, project_id: str, name: str) -> str:
    response = client.post(
        f"/projects/{project_id}/literature",
        data={"name": name},
        files={"original": ("a.txt", b"pump text", "application/octet-stream")},
    )
    assert response.status_code == 201, response.text
    literature_id: str = response.json()["id"]
    return literature_id


def _chunks(
    client: TestClient, project_id: str, literature_id: str, contents: Sequence[str]
) -> list[dict[str, object]]:
    response = client.post(
        f"/projects/{project_id}/literature/{literature_id}/chunks",
        json={"chunks": [{"content": content} for content in contents]},
    )
    assert response.status_code == 201, response.text
    chunks: list[dict[str, object]] = response.json()
    return chunks


def _model(client: TestClient, project_id: str) -> str:
    created = client.post(f"/projects/{project_id}/models", json=_MODEL)
    assert created.status_code == 201, created.text
    model_id: str = created.json()["id"]
    return model_id


def _pair(
    genre_title: str,
    audience_title: str,
    *,
    genre_desc: str = "体裁描述",
    audience_desc: str = "受众描述",
    is_active: bool = True,
) -> dict[str, object]:
    return {
        "genre_title": genre_title,
        "genre_desc": genre_desc,
        "audience_title": audience_title,
        "audience_desc": audience_desc,
        "is_active": is_active,
    }


def _put_pairs(
    client: TestClient, project_id: str, literature_id: str, pairs: list[dict[str, object]]
) -> Any:
    return client.put(
        f"/projects/{project_id}/literature/{literature_id}/ga-pairs",
        json={"pairs": pairs},
    )


def _ga_path(project_id: str, literature_id: str) -> str:
    return f"/projects/{project_id}/literature/{literature_id}/ga-pairs"


def _create_question(
    client: TestClient, project_id: str, chunk_id: object, text: str
) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/questions", json={"chunk_id": chunk_id, "text": text}
    )
    assert response.status_code == 201, response.text
    question: dict[str, object] = response.json()
    return question


def _set_question_ga_pair(
    database_url: str, question_id: object, ga_pair_id: object
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE question.question SET ga_pair_id = %s WHERE id = %s",
            (ga_pair_id, question_id),
        )


def _question_row(
    database_url: str, question_id: object
) -> tuple[object, ...] | None:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT text, ga_pair_id FROM question.question WHERE id = %s",
            (question_id,),
        ).fetchone()
    return None if row is None else tuple(row)


def _question_count(database_url: str, project_id: str) -> int:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT count(*) FROM question.question WHERE project_id = %s",
            (project_id,),
        ).fetchone()
    assert row is not None
    return int(row[0])


def _pair_count(database_url: str, literature_id: str) -> int:
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT count(*) FROM literature.ga_pair WHERE literature_id = %s",
            (literature_id,),
        ).fetchone()
    assert row is not None
    return int(row[0])


def _llm_pairs(count: int, prefix: str = "生成") -> str:
    return json.dumps(
        [
            {
                "genre": {
                    "title": f"{prefix}体裁{index}",
                    "description": f"{prefix}体裁描述{index}",
                },
                "audience": {
                    "title": f"{prefix}受众{index}",
                    "description": f"{prefix}受众描述{index}",
                },
            }
            for index in range(1, count + 1)
        ],
        ensure_ascii=False,
    )


def test_ga_list_is_empty_then_ordered_by_pair_number(client: TestClient) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")

    empty = client.get(_ga_path(project_id, literature_id))

    assert empty.status_code == 200
    assert empty.json() == []

    created = _put_pairs(
        client,
        project_id,
        literature_id,
        [
            _pair("培训材料", "新员工", genre_desc="讲操作", audience_desc="刚入厂"),
            _pair("考试", "持证人员"),
            _pair("案例分析", "工程师", is_active=False),
        ],
    )
    assert created.status_code == 200, created.text
    listed = client.get(_ga_path(project_id, literature_id))

    assert listed.status_code == 200
    items = listed.json()
    assert [item["pair_number"] for item in items] == [1, 2, 3]
    assert [item["genre_title"] for item in items] == ["培训材料", "考试", "案例分析"]
    assert items[0]["genre_desc"] == "讲操作"
    assert items[0]["audience_desc"] == "刚入厂"
    assert [item["is_active"] for item in items] == [True, True, False]
    assert all(item["project_id"] == project_id for item in items)
    assert all(item["literature_id"] == literature_id for item in items)
    assert [item["id"] for item in items] == [item["id"] for item in created.json()]


def test_ga_put_replaces_the_group_and_clears_every_question_reference(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["给水泵启动前应检查进口压力。"])[0]
    old = _put_pairs(
        client,
        project_id,
        literature_id,
        [_pair("旧体裁一", "旧受众一"), _pair("旧体裁二", "旧受众二")],
    ).json()
    first_question = _create_question(
        client, project_id, chunk["id"], "给水泵启动前要检查什么？"
    )
    second_question = _create_question(
        client, project_id, chunk["id"], "启动后要运行多久？"
    )
    _set_question_ga_pair(database_url, first_question["id"], old[0]["id"])
    _set_question_ga_pair(database_url, second_question["id"], old[1]["id"])

    replaced = _put_pairs(
        client,
        project_id,
        literature_id,
        [
            _pair("新体裁一", "新受众一", genre_desc="新体裁描述一"),
            _pair("新体裁二", "新受众二", is_active=False),
        ],
    )

    assert replaced.status_code == 200, replaced.text
    new = replaced.json()
    assert [item["pair_number"] for item in new] == [1, 2]
    assert [item["genre_title"] for item in new] == ["新体裁一", "新体裁二"]
    assert new[0]["genre_desc"] == "新体裁描述一"
    assert new[1]["is_active"] is False
    assert set(item["id"] for item in new).isdisjoint(item["id"] for item in old)
    assert client.get(_ga_path(project_id, literature_id)).json() == new

    # 问题本身不删，只把引用旧对的 ga_pair_id 置空。
    assert _question_row(database_url, first_question["id"]) == (
        "给水泵启动前要检查什么？",
        None,
    )
    assert _question_row(database_url, second_question["id"]) == (
        "启动后要运行多久？",
        None,
    )
    assert _question_count(database_url, project_id) == 2


def test_ga_put_with_an_empty_group_clears_all_pairs(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _put_pairs(client, project_id, literature_id, [_pair("培训材料", "新员工")])

    cleared = _put_pairs(client, project_id, literature_id, [])

    assert cleared.status_code == 200
    assert cleared.json() == []
    assert client.get(_ga_path(project_id, literature_id)).json() == []
    assert _pair_count(database_url, literature_id) == 0


def test_ga_put_checks_project_then_literature_then_fields(client: TestClient) -> None:
    owner = _project(client)
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, owner, "给水泵运行规程")
    other_literature = _literature(client, other, "电网检修记录")
    blank_genre = [_pair("   ", "新员工")]

    missing_project = _put_pairs(client, str(uuid4()), literature_id, blank_genre)
    foreign_literature = _put_pairs(client, owner, other_literature, blank_genre)
    blank = _put_pairs(client, owner, literature_id, blank_genre)
    blank_audience = _put_pairs(
        client, owner, literature_id, [_pair("培训材料", "  ")]
    )
    extra_key = client.put(
        _ga_path(owner, literature_id),
        json={"pairs": [{**_pair("培训材料", "新员工"), "other": "x"}]},
    )

    assert missing_project.status_code == 404
    assert missing_project.json()["detail"] == (
        f"project {missing_project.request.url.path.split('/')[2]} was not found"
    )
    assert foreign_literature.status_code == 404
    assert foreign_literature.json()["detail"] == (
        f"literature {other_literature} was not found"
    )
    assert blank.status_code == 422
    assert blank.json()["detail"] == "genre_title is required"
    assert blank_audience.status_code == 422
    assert blank_audience.json()["detail"] == "audience_title is required"
    assert extra_key.status_code == 422
    assert isinstance(extra_key.json()["detail"], list)


def test_ga_generate_append_adds_five_pairs_after_the_current_max(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["给水泵启动前应检查进口压力。"])
    model_id = _model(client, project_id)
    existing = _put_pairs(
        client,
        project_id,
        literature_id,
        [
            _pair("旧体裁一", "旧受众一"),
            _pair("旧体裁二", "旧受众二", is_active=False),
        ],
    ).json()
    fake = FakeClient([_llm_pairs(5)])
    factory = FakeFactory(fake)

    with TestClient(
        create_app(
            database_url, LocalObjectStore(storage_root), factory
        )
    ) as app:
        generated = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "append"},
        )

    assert generated.status_code == 201, generated.text
    items = generated.json()
    assert len(items) == 7
    assert [item["pair_number"] for item in items] == [1, 2, 3, 4, 5, 6, 7]
    assert [item["id"] for item in items[:2]] == [item["id"] for item in existing]
    assert items[1]["is_active"] is False
    assert all(item["is_active"] is True for item in items[2:])
    assert [item["genre_title"] for item in items[2:]] == [
        f"生成体裁{index}" for index in range(1, 6)
    ]
    assert _pair_count(database_url, literature_id) == 7
    assert len(fake.prompts) == 1
    assert [model.id for model in factory.models] == [UUID(model_id)]
    assert factory.models[0].api_key == "sk-only-in-config"


def test_ga_generate_overwrite_replaces_the_group_and_clears_references(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    _model(client, project_id)
    old = _put_pairs(
        client,
        project_id,
        literature_id,
        [_pair("旧体裁一", "旧受众一"), _pair("旧体裁二", "旧受众二")],
    ).json()
    question = _create_question(client, project_id, chunk["id"], "问题？")
    _set_question_ga_pair(database_url, question["id"], old[0]["id"])
    fake = FakeClient([_llm_pairs(5)])

    with _app_with_fake(database_url, storage_root, fake) as app:
        generated = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    assert generated.status_code == 201, generated.text
    items = generated.json()
    assert len(items) == 5
    assert [item["pair_number"] for item in items] == [1, 2, 3, 4, 5]
    assert set(item["id"] for item in items).isdisjoint(item["id"] for item in old)
    assert all(item["is_active"] is True for item in items)
    assert [item["genre_title"] for item in items] == [
        f"生成体裁{index}" for index in range(1, 6)
    ]
    assert _pair_count(database_url, literature_id) == 5
    assert _question_row(database_url, question["id"]) == ("问题？", None)
    assert _question_count(database_url, project_id) == 1


def test_ga_generate_concatenates_chunks_in_id_order_and_truncates_to_50000(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunks = _chunks(client, project_id, literature_id, ["甲" * 40000, "乙" * 20000])
    _model(client, project_id)
    ordered = sorted(chunks, key=lambda item: str(item["id"]))
    expected = "".join(str(item["content"]) for item in ordered)[:50000]
    fake = FakeClient([_llm_pairs(5)])

    with _app_with_fake(database_url, storage_root, fake) as app:
        generated = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    assert generated.status_code == 201, generated.text
    prompt = fake.prompts[0]
    assert expected in prompt
    assert len(expected) == 50000
    assert "乙" * 10001 not in prompt


def test_ga_generate_strips_think_blocks_and_code_fences(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["正文。"])
    _model(client, project_id)
    output = "<think>先分析原文</think>\n```json\n" + _llm_pairs(5, "解析") + "\n```"
    fake = FakeClient([output])

    with _app_with_fake(database_url, storage_root, fake) as app:
        generated = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    assert generated.status_code == 201, generated.text
    items = generated.json()
    assert len(items) == 5
    assert [item["genre_title"] for item in items] == [
        f"解析体裁{index}" for index in range(1, 6)
    ]
    assert items[0]["genre_desc"] == "解析体裁描述1"
    assert items[0]["audience_desc"] == "解析受众描述1"


def test_ga_generate_pads_with_fallbacks_and_takes_the_first_five(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["正文。"])
    _model(client, project_id)
    too_few = json.dumps(
        [
            {
                "genre": {"title": "保留体裁一", "description": "保留描述一"},
                "audience": {"title": "保留受众一", "description": "保留受众描述一"},
            },
            {
                "genre": {"title": "保留体裁二", "description": "保留描述二"},
                "audience": {"title": "保留受众二", "description": "保留受众描述二"},
            },
        ],
        ensure_ascii=False,
    )
    fake = FakeClient([too_few, _llm_pairs(7, "多余"), "这不是 JSON"])

    with _app_with_fake(database_url, storage_root, fake) as app:
        padded = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )
        truncated = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )
        unparseable = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    assert padded.status_code == 201, padded.text
    padded_items = padded.json()
    assert len(padded_items) == 5
    assert [item["genre_title"] for item in padded_items] == [
        "保留体裁一",
        "保留体裁二",
        *_ZH_FALLBACK_TITLES[2:],
    ]

    assert truncated.status_code == 201, truncated.text
    truncated_items = truncated.json()
    assert len(truncated_items) == 5
    assert [item["genre_title"] for item in truncated_items] == [
        f"多余体裁{index}" for index in range(1, 6)
    ]

    assert unparseable.status_code == 201, unparseable.text
    unparseable_items = unparseable.json()
    assert len(unparseable_items) == 5
    assert [item["genre_title"] for item in unparseable_items] == _ZH_FALLBACK_TITLES
    assert all(item["is_active"] is True for item in unparseable_items)


def test_ga_generate_uses_the_prompt_and_fallback_for_the_project_language(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["正文。"])
    _model(client, project_id)
    fake = FakeClient(["坏掉的输出", "坏掉的输出", "坏掉的输出"])

    with _app_with_fake(database_url, storage_root, fake) as app:
        source = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )
        client.patch(
            f"/projects/{project_id}/settings", json={"question_language": "zh"}
        )
        chinese = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )
        client.patch(
            f"/projects/{project_id}/settings", json={"question_language": "en"}
        )
        english = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    source_prompt, chinese_prompt, english_prompt = fake.prompts
    assert "体裁与受众设计专家" in source_prompt
    assert "用与原文相同的语言" in source_prompt
    assert [item["genre_title"] for item in source.json()] == _ZH_FALLBACK_TITLES

    assert "体裁与受众设计专家" in chinese_prompt
    assert "用与原文相同的语言" not in chinese_prompt
    assert [item["genre_title"] for item in chinese.json()] == _ZH_FALLBACK_TITLES

    assert "Genre & Audience Design Specialist" in english_prompt
    assert "用与原文相同的语言" not in english_prompt
    assert [item["genre_title"] for item in english.json()] == _EN_FALLBACK_TITLES


def test_ga_generate_returns_502_and_writes_nothing_when_the_model_call_fails(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["正文。"])
    _model(client, project_id)
    existing = _put_pairs(
        client, project_id, literature_id, [_pair("旧体裁", "旧受众")]
    ).json()
    fake = FakeClient(
        [LlmRejected(401), LlmTimeout(), LlmUpstreamError("upstream model failed", 500)]
    )

    with _app_with_fake(database_url, storage_root, fake) as app:
        rejected = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )
        timed_out = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "append"},
        )
        failed = app.post(
            f"{_ga_path(project_id, literature_id)}/generate",
            json={"mode": "overwrite"},
        )

    assert rejected.status_code == 502
    assert rejected.json()["detail"] == "upstream model rejected the request (status 401)"
    assert timed_out.status_code == 502
    assert timed_out.json()["detail"] == "upstream model request timed out"
    assert failed.status_code == 502
    assert failed.json()["detail"] == "upstream model failed (status 500)"
    assert _pair_count(database_url, literature_id) == 1
    assert client.get(_ga_path(project_id, literature_id)).json() == existing


def test_ga_generate_requires_chunks_and_a_selected_model(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    chunks_project = _project(client)
    chunks_literature = _literature(client, chunks_project, "没有块")
    _model(client, chunks_project)
    no_model_project = _project(client, "没有模型")
    no_model_literature = _literature(client, no_model_project, "有块")
    _chunks(client, no_model_project, no_model_literature, ["正文。"])
    fake = FakeClient([])

    with _app_with_fake(database_url, storage_root, fake) as app:
        no_chunks = app.post(
            f"{_ga_path(chunks_project, chunks_literature)}/generate",
            json={"mode": "overwrite"},
        )
        no_model = app.post(
            f"{_ga_path(no_model_project, no_model_literature)}/generate",
            json={"mode": "overwrite"},
        )
        bad_mode = app.post(
            f"{_ga_path(no_model_project, no_model_literature)}/generate",
            json={"mode": "sometimes"},
        )
        missing_project = app.post(
            f"/projects/{uuid4()}/literature/{no_model_literature}/ga-pairs/generate",
            json={"mode": "overwrite"},
        )

    assert no_chunks.status_code == 422
    assert no_chunks.json()["detail"] == "literature has no chunks"
    assert no_model.status_code == 422
    assert no_model.json()["detail"] == "no model is selected"
    assert bad_mode.status_code == 422
    assert isinstance(bad_mode.json()["detail"], list)
    assert missing_project.status_code == 404
    assert fake.prompts == []


def test_ga_patch_only_changes_is_active(
    client: TestClient, database_url: str
) -> None:
    owner = _project(client)
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, owner, "给水泵运行规程")
    other_literature = _literature(client, other, "电网检修记录")
    pair = _put_pairs(
        client, owner, literature_id, [_pair("培训材料", "新员工", genre_desc="讲操作")]
    ).json()[0]

    patched = client.patch(
        f"{_ga_path(owner, literature_id)}/{pair['id']}",
        json={"is_active": False},
    )
    extra_key = client.patch(
        f"{_ga_path(owner, literature_id)}/{pair['id']}",
        json={"is_active": True, "genre_title": "改标题"},
    )
    not_bool = client.patch(
        f"{_ga_path(owner, literature_id)}/{pair['id']}",
        json={"is_active": "yes"},
    )
    missing_pair = client.patch(
        f"{_ga_path(owner, literature_id)}/{uuid4()}", json={"is_active": True}
    )
    foreign_literature = client.patch(
        f"{_ga_path(owner, other_literature)}/{pair['id']}", json={"is_active": True}
    )

    assert patched.status_code == 200, patched.text
    updated = patched.json()
    assert updated["id"] == pair["id"]
    assert updated["is_active"] is False
    assert updated["genre_title"] == "培训材料"
    assert updated["genre_desc"] == "讲操作"
    assert updated["audience_title"] == "新员工"
    assert updated["pair_number"] == 1
    assert client.get(_ga_path(owner, literature_id)).json() == [updated]

    assert extra_key.status_code == 422
    assert isinstance(extra_key.json()["detail"], list)
    assert not_bool.status_code == 422
    assert missing_pair.status_code == 404
    assert missing_pair.json()["detail"] == f"ga pair {missing_pair.request.url.path.rsplit('/', 1)[-1]} was not found"
    assert foreign_literature.status_code == 404
    assert foreign_literature.json()["detail"] == (
        f"literature {other_literature} was not found"
    )
    assert _pair_count(database_url, literature_id) == 1


def test_ga_delete_keeps_the_question_and_clears_its_reference(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pairs = _put_pairs(
        client,
        project_id,
        literature_id,
        [_pair("要删的体裁", "要删的受众"), _pair("留下的体裁", "留下的受众")],
    ).json()
    question = _create_question(client, project_id, chunk["id"], "问题？")
    _set_question_ga_pair(database_url, question["id"], pairs[0]["id"])

    deleted = client.delete(f"{_ga_path(project_id, literature_id)}/{pairs[0]['id']}")

    assert deleted.status_code == 204
    assert deleted.content == b""
    remaining = client.get(_ga_path(project_id, literature_id)).json()
    assert [item["id"] for item in remaining] == [pairs[1]["id"]]
    assert remaining[0]["pair_number"] == 2
    assert _question_row(database_url, question["id"]) == ("问题？", None)
    assert _question_count(database_url, project_id) == 1

    again = client.delete(f"{_ga_path(project_id, literature_id)}/{pairs[0]['id']}")
    assert again.status_code == 404
    assert again.json()["detail"] == f"ga pair {pairs[0]['id']} was not found"


def test_ga_routes_treat_a_foreign_literature_as_missing(client: TestClient) -> None:
    owner = _project(client)
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, owner, "给水泵运行规程")
    pair = _put_pairs(
        client, owner, literature_id, [_pair("培训材料", "新员工")]
    ).json()[0]

    listed = client.get(_ga_path(other, literature_id))
    replaced = _put_pairs(client, other, literature_id, [_pair("培训材料", "新员工")])
    generated = client.post(
        f"{_ga_path(other, literature_id)}/generate", json={"mode": "overwrite"}
    )
    patched = client.patch(
        f"{_ga_path(other, literature_id)}/{pair['id']}", json={"is_active": False}
    )
    deleted = client.delete(f"{_ga_path(other, literature_id)}/{pair['id']}")

    for response in (listed, replaced, generated, patched, deleted):
        assert response.status_code == 404
        assert response.json()["detail"] == f"literature {literature_id} was not found"


def test_ga_literature_list_filters_literature_without_any_pairs(
    client: TestClient,
) -> None:
    project_id = _project(client)
    without = _literature(client, project_id, "还没有 GA 对")
    with_active = _literature(client, project_id, "有启用的对")
    with_inactive = _literature(client, project_id, "只有停用的对")
    _put_pairs(client, project_id, with_active, [_pair("培训材料", "新员工")])
    _put_pairs(
        client,
        project_id,
        with_inactive,
        [_pair("培训材料", "新员工", is_active=False)],
    )

    filtered = client.get(
        f"/projects/{project_id}/literature", params={"without_ga_pairs": "true"}
    )
    unfiltered = client.get(f"/projects/{project_id}/literature")
    explicitly_false = client.get(
        f"/projects/{project_id}/literature", params={"without_ga_pairs": "false"}
    )

    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [without]
    assert filtered.json()["total"] == 1
    assert {item["id"] for item in unfiltered.json()["items"]} == {
        without,
        with_active,
        with_inactive,
    }
    assert explicitly_false.json()["total"] == 3
