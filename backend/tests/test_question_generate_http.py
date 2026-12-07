import json
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.llm.domain import (
    LlmClient,
    LlmClientFactory,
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

type Responder = Callable[[str, int], str | Exception]


class FakeLlm:
    """按顺序回答，并记下每次收到的提示词。"""

    def __init__(self, respond: Responder) -> None:
        self._respond = respond
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        index = len(self.prompts)
        self.prompts.append(prompt)
        result = self._respond(prompt, index)
        if isinstance(result, Exception):
            raise result
        return result


class FakeFactory:
    def __init__(self, llm: FakeLlm) -> None:
        self.llm = llm
        self.models: list[ProjectModel] = []

    def client_for(self, model: ProjectModel) -> LlmClient:
        self.models.append(model)
        return self.llm


def _app(database_url: str, storage_root: Path, llm: FakeLlm) -> TestClient:
    return TestClient(
        create_app(database_url, LocalObjectStore(storage_root), FakeFactory(llm))
    )


def _sequence(*results: str | Exception) -> Responder:
    remaining = list(results)

    def respond(prompt: str, index: int) -> str | Exception:
        return remaining.pop(0)

    return respond


def _by_marker(routes: dict[str, list[str | Exception]]) -> Responder:
    """按提示词里的体裁标题挑这一对的回答，避免依赖并行/串行顺序。"""
    queues = {marker: list(values) for marker, values in routes.items()}

    def respond(prompt: str, index: int) -> str | Exception:
        for marker, queue in queues.items():
            if marker in prompt:
                return queue.pop(0) if len(queue) > 1 else queue[0]
        raise AssertionError(f"unexpected prompt: {prompt}")

    return respond


def _project(client: TestClient, name: str = "电厂规程问答") -> str:
    response = client.post("/projects", json={"name": name})
    assert response.status_code == 201, response.text
    project_id: str = response.json()["id"]
    return project_id


def _model(client: TestClient, project_id: str) -> str:
    response = client.post(f"/projects/{project_id}/models", json=_MODEL)
    assert response.status_code == 201, response.text
    model_id: str = response.json()["id"]
    return model_id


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


def _add_ga_pair(
    database_url: str,
    project_id: str,
    literature_id: str,
    pair_number: int,
    genre_title: str,
    audience_title: str,
    *,
    genre_desc: str = "写成排查步骤。",
    audience_desc: str = "熟悉现场设备。",
    active: bool = True,
) -> str:
    pair_id = str(uuid4())
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            """
            INSERT INTO literature.ga_pair (
                id, project_id, literature_id, pair_number,
                genre_title, genre_desc, audience_title, audience_desc,
                is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), now())
            """,
            (
                pair_id,
                project_id,
                literature_id,
                pair_number,
                genre_title,
                genre_desc,
                audience_title,
                audience_desc,
                active,
            ),
        )
    return pair_id


def _generate(
    client: TestClient, project_id: str, chunk_id: object, **body: object
):
    return client.post(
        f"/projects/{project_id}/chunks/{chunk_id}/questions/generate", json=body
    )


def _questions(database_url: str) -> list[tuple[UUID, UUID, str, UUID | None, datetime]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            """
            SELECT project_id, chunk_id, text, ga_pair_id, created_at
            FROM question.question
            ORDER BY id
            """
        ).fetchall()
    return rows


def _json_array(*texts: str) -> str:
    return json.dumps(list(texts), ensure_ascii=False)


def test_generate_rejects_a_missing_project_a_missing_chunk_and_a_foreign_chunk(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    owner = _project(client)
    _model(client, owner)
    literature_id = _literature(client, owner, "给水泵运行规程")
    chunk = _chunks(client, owner, literature_id, ["给水泵启动前应检查进口压力。"])[0]
    other = _project(client, "电网检修记录")
    other_literature = _literature(client, other, "电网检修记录")
    other_chunk = _chunks(client, other, other_literature, ["线路检修正文。"])[0]
    missing = str(uuid4())

    with _app(database_url, storage_root, FakeLlm(_sequence())) as api:
        missing_project = _generate(api, missing, chunk["id"])
        missing_chunk = _generate(api, owner, missing)
        foreign_chunk = _generate(api, owner, other_chunk["id"])

    assert missing_project.status_code == 404
    assert missing_project.json()["detail"] == f"project {missing} was not found"
    assert missing_chunk.status_code == 404
    assert missing_chunk.json()["detail"] == f"chunk {missing} was not found"
    assert foreign_chunk.status_code == 404
    assert (
        foreign_chunk.json()["detail"] == f"chunk {other_chunk['id']} was not found"
    )


def test_generate_requires_a_selected_model(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    llm = FakeLlm(_sequence())

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"])

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    assert llm.prompts == []


@pytest.mark.parametrize("count", [0, 51, 2.5])
def test_generate_rejects_a_count_outside_1_to_50(
    client: TestClient, database_url: str, storage_root: Path, count: object
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    llm = FakeLlm(_sequence())

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=count)

    assert response.status_code == 422
    assert llm.prompts == []


@pytest.mark.parametrize(
    ("length", "expected"),
    [
        (20, 1),
        (250, 2),
        (24001, 50),
    ],
)
def test_generate_defaults_count_from_the_chunk_length(
    client: TestClient,
    database_url: str,
    storage_root: Path,
    length: int,
    expected: int,
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["泵" * length])[0]
    client.patch(
        f"/projects/{project_id}/settings",
        json={"question_prompt": "生成 {{count}} 个问题。\n{{text}}"},
    )
    llm = FakeLlm(
        _sequence(_json_array(*(f"默认题 {index}" for index in range(expected))))
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"])

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["requested_count"] == expected
    assert body["created_count"] == expected
    assert f"生成 {expected} 个问题。" in llm.prompts[0]
    assert "{{count}}" not in llm.prompts[0]


def test_generate_without_ga_pairs_calls_once_and_stores_no_pair(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    llm = FakeLlm(_sequence(_json_array("第一问？", "第二问？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=2)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 1
    assert body["pairs"] == []
    assert body["requested_count"] == 2
    assert body["created_count"] == 2
    assert [question["text"] for question in body["questions"]] == [
        "第一问？",
        "第二问？",
    ]
    assert [question["ga_pair"] for question in body["questions"]] == [None, None]
    assert {question["project_id"] for question in body["questions"]} == {project_id}
    assert {question["chunk_id"] for question in body["questions"]} == {chunk["id"]}


def test_generate_calls_each_active_pair_in_pair_number_order(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    first_pair = _add_ga_pair(
        database_url, project_id, literature_id, 1, "培训材料", "新员工"
    )
    second_pair = _add_ga_pair(
        database_url, project_id, literature_id, 2, "考试", "持证人员"
    )
    _add_ga_pair(
        database_url,
        project_id,
        literature_id,
        3,
        "停用的对",
        "谁",
        active=False,
    )
    llm = FakeLlm(
        _sequence(
            _json_array("培训第一问？", "培训第二问？"),
            _json_array("考试第一问？", "考试第二问？"),
        )
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=2)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 2
    assert "培训材料" in llm.prompts[0]
    assert "考试" in llm.prompts[1]
    assert all("停用的对" not in prompt for prompt in llm.prompts)
    assert body["requested_count"] == 4
    assert body["created_count"] == 4
    assert [pair["ga_pair_id"] for pair in body["pairs"]] == [
        first_pair,
        second_pair,
    ]
    assert [pair["ok"] for pair in body["pairs"]] == [True, True]
    assert [pair["error"] for pair in body["pairs"]] == [None, None]
    first_questions = [
        question for question in body["questions"] if question["ga_pair"]["id"] == first_pair
    ]
    second_questions = [
        question
        for question in body["questions"]
        if question["ga_pair"]["id"] == second_pair
    ]
    assert [question["text"] for question in first_questions] == [
        "培训第一问？",
        "培训第二问？",
    ]
    assert [question["text"] for question in second_questions] == [
        "考试第一问？",
        "考试第二问？",
    ]


def test_generate_after_the_literature_is_deleted_treats_the_chunk_as_pairless(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    _add_ga_pair(database_url, project_id, literature_id, 1, "培训材料", "新员工")
    deleted = client.delete(
        f"/projects/{project_id}/literature/{literature_id}",
        params={"keep_chunks": "true"},
    )
    assert deleted.status_code == 204
    llm = FakeLlm(_sequence(_json_array("文献删了也能出题？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 1
    assert body["pairs"] == []
    assert body["questions"][0]["ga_pair"] is None


def test_generate_builds_the_prompt_in_the_documented_order(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    content = "给水泵启动前应检查进口压力，出口阀全关。"
    chunk = _chunks(client, project_id, literature_id, [content])[0]
    pair_id = _add_ga_pair(
        database_url,
        project_id,
        literature_id,
        1,
        "故障检修",
        "检修工",
        genre_desc="写成排查步骤。",
        audience_desc="熟悉现场设备。",
    )
    client.patch(
        f"/projects/{project_id}/settings",
        json={
            "question_prompt": (
                "项目自定义指令：请产出 {{count}} 个问题。\n"
                "正文如下：\n{{text}}\n自定义结尾。"
            ),
            "question_language": "zh",
        },
    )
    llm = FakeLlm(_sequence(_json_array("泵怎么启动？", "启动前查什么？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=2)

    assert response.status_code == 201, response.text
    assert response.json()["pairs"][0]["ga_pair_id"] == pair_id
    prompt = llm.prompts[0]
    assert "项目自定义指令：请产出 2 个问题。" in prompt
    assert f"正文如下：\n{content}\n自定义结尾。" in prompt
    assert "{{text}}" not in prompt
    assert "{{count}}" not in prompt
    for marker in ("故障检修", "写成排查步骤。", "检修工", "熟悉现场设备。"):
        assert marker in prompt
    assert "中文" in prompt
    assert "JSON" in prompt
    assert prompt.index("项目自定义指令") < prompt.index("故障检修")
    assert prompt.index("故障检修") < prompt.index("中文")
    assert prompt.index("中文") < prompt.index("JSON")


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("source", "跟随原文"),
        ("zh", "中文"),
        ("en", "英文"),
    ],
)
def test_generate_writes_the_output_language_instruction(
    client: TestClient,
    database_url: str,
    storage_root: Path,
    language: str,
    expected: str,
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    client.patch(
        f"/projects/{project_id}/settings", json={"question_language": language}
    )
    llm = FakeLlm(_sequence(_json_array("问题？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    prompt = llm.prompts[0]
    if language == "en":
        assert "英文" in prompt or "English" in prompt
    else:
        assert expected in prompt


def test_generate_strips_think_and_code_fences_and_cleans_items(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    messy = (
        '<think time="1">先想一想怎么出题。</think time="1">\n'
        "```json\n"
        "[\n"
        '  "  第一问？ ",\n'
        '  "第一问？",\n'
        '  "",\n'
        '  "   ",\n'
        "  42,\n"
        '  {"text": "不是字符串"},\n'
        "  null,\n"
        '  "第二问？"\n'
        "]\n"
        "```\n"
        "以上是结果。"
    )
    llm = FakeLlm(_sequence(messy))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=5)

    assert response.status_code == 201, response.text
    body = response.json()
    assert [question["text"] for question in body["questions"]] == [
        "第一问？",
        "第二问？",
    ]
    assert body["requested_count"] == 5
    assert body["created_count"] == 2
    assert [row[2] for row in _questions(database_url)] == ["第一问？", "第二问？"]


def test_generate_truncates_extra_items_to_count(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    llm = FakeLlm(_sequence(_json_array("一？", "二？", "三？", "四？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=2)

    assert response.status_code == 201, response.text
    body = response.json()
    assert [question["text"] for question in body["questions"]] == ["一？", "二？"]
    assert body["requested_count"] == 2
    assert body["created_count"] == 2


def test_generate_retries_a_parse_failure_once_with_the_same_prompt(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pair_id = _add_ga_pair(database_url, project_id, literature_id, 1, "培训材料", "新员工")
    llm = FakeLlm(_sequence("这不是 JSON", _json_array("重试后的问题？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 2
    assert llm.prompts[0] == llm.prompts[1]
    assert [question["text"] for question in body["questions"]] == ["重试后的问题？"]
    assert body["questions"][0]["ga_pair"]["id"] == pair_id
    assert body["pairs"] == [{"ga_pair_id": pair_id, "ok": True, "error": None}]
    assert [row[3] for row in _questions(database_url)] == [UUID(pair_id)]


def test_generate_records_a_failed_pair_and_still_saves_the_others(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    good_pair = _add_ga_pair(
        database_url, project_id, literature_id, 1, "好的体裁", "好受众"
    )
    bad_pair = _add_ga_pair(
        database_url, project_id, literature_id, 2, "坏的体裁", "坏受众"
    )
    llm = FakeLlm(
        _by_marker(
            {
                "好的体裁": [_json_array("好问题？")],
                "坏的体裁": ["不是 JSON", "还不是 JSON"],
            }
        )
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 3
    assert [question["text"] for question in body["questions"]] == ["好问题？"]
    assert body["questions"][0]["ga_pair"]["id"] == good_pair
    assert body["requested_count"] == 2
    assert body["created_count"] == 1
    assert body["pairs"][0] == {
        "ga_pair_id": good_pair,
        "ok": True,
        "error": None,
    }
    assert body["pairs"][1]["ga_pair_id"] == bad_pair
    assert body["pairs"][1]["ok"] is False
    assert isinstance(body["pairs"][1]["error"], str)
    assert body["pairs"][1]["error"]
    assert [(row[2], row[3]) for row in _questions(database_url)] == [
        ("好问题？", UUID(good_pair))
    ]


def test_generate_returns_502_and_saves_nothing_when_every_pair_fails(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    _add_ga_pair(database_url, project_id, literature_id, 1, "甲体裁", "甲受众")
    _add_ga_pair(database_url, project_id, literature_id, 2, "乙体裁", "乙受众")
    llm = FakeLlm(
        _by_marker(
            {
                "甲体裁": ["不是 JSON", "还不是 JSON"],
                "乙体裁": ["也不是 JSON", "仍然不是 JSON"],
            }
        )
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 502
    assert len(llm.prompts) == 4
    assert _questions(database_url) == []


@pytest.mark.parametrize(
    ("error", "status"),
    [
        pytest.param(LlmTimeout(), 504, id="timeout"),
        pytest.param(
            LlmUpstreamError("upstream model failed", 500), 502, id="upstream"
        ),
    ],
)
def test_generate_does_not_retry_a_failed_model_call(
    client: TestClient,
    database_url: str,
    storage_root: Path,
    error: Exception,
    status: int,
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    _add_ga_pair(database_url, project_id, literature_id, 1, "培训材料", "新员工")
    llm = FakeLlm(_sequence(error))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == status
    assert len(llm.prompts) == 1
    assert _questions(database_url) == []


def test_a_failed_model_call_marks_only_that_pair_failed(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    timed_out_pair = _add_ga_pair(
        database_url, project_id, literature_id, 1, "超时体裁", "超时受众"
    )
    good_pair = _add_ga_pair(
        database_url, project_id, literature_id, 2, "成功体裁", "成功受众"
    )
    llm = FakeLlm(
        _by_marker(
            {
                "超时体裁": [LlmTimeout()],
                "成功体裁": [_json_array("成功的问题？")],
            }
        )
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(llm.prompts) == 2
    assert body["pairs"][0]["ga_pair_id"] == timed_out_pair
    assert body["pairs"][0]["ok"] is False
    assert isinstance(body["pairs"][0]["error"], str)
    assert body["pairs"][1] == {
        "ga_pair_id": good_pair,
        "ok": True,
        "error": None,
    }
    assert [question["text"] for question in body["questions"]] == ["成功的问题？"]
    assert [(row[2], row[3]) for row in _questions(database_url)] == [
        ("成功的问题？", UUID(good_pair))
    ]


def test_deduplication_is_per_pair_and_does_not_cross_pairs(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    first_pair = _add_ga_pair(
        database_url, project_id, literature_id, 1, "培训材料", "新员工"
    )
    second_pair = _add_ga_pair(
        database_url, project_id, literature_id, 2, "考试", "持证人员"
    )
    llm = FakeLlm(
        _sequence(_json_array("同一个问题？"), _json_array("同一个问题？"))
    )

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=1)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["created_count"] == 2
    assert [question["text"] for question in body["questions"]] == [
        "同一个问题？",
        "同一个问题？",
    ]
    assert [question["ga_pair"]["id"] for question in body["questions"]] == [
        first_pair,
        second_pair,
    ]
    assert [(row[2], row[3]) for row in _questions(database_url)] == [
        ("同一个问题？", UUID(first_pair)),
        ("同一个问题？", UUID(second_pair)),
    ]


def test_generate_persists_the_documented_columns(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client)
    _model(client, project_id)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pair_id = _add_ga_pair(database_url, project_id, literature_id, 1, "培训材料", "新员工")
    llm = FakeLlm(_sequence(_json_array("  第一问？ ", "第二问？")))

    with _app(database_url, storage_root, llm) as api:
        response = _generate(api, project_id, chunk["id"], count=2)

    assert response.status_code == 201, response.text
    rows = _questions(database_url)
    assert [(str(row[0]), str(row[1]), row[2], str(row[3])) for row in rows] == [
        (project_id, str(chunk["id"]), "第一问？", pair_id),
        (project_id, str(chunk["id"]), "第二问？", pair_id),
    ]
    assert all(isinstance(row[4], datetime) for row in rows)
    assert [question["created_at"] for question in response.json()["questions"]]
