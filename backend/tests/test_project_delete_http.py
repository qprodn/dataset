from collections.abc import Mapping
from pathlib import Path
from typing import LiteralString
from uuid import UUID, uuid4

import psycopg
from fastapi.testclient import TestClient

_MODEL = {
    "name": "删项目用的模型",
    "base_url": "http://127.0.0.1:9/v1",
    "api_key": "sk-project-delete",
    "model_name": "e2e-model",
}


def _project(client: TestClient, name: str) -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201, created.text
    return created.json()["id"]


def _imported(
    client: TestClient,
    project_id: str,
    *,
    name: str = "给水泵运行规程",
    metadata: str = '{"来源": "电厂"}',
) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/literature",
        data={"name": name, "metadata": metadata},
        files={"original": ("a.txt", b"pump text", "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _uploaded(
    client: TestClient,
    project_id: str,
    literature_id: object,
    chunks: list[dict[str, object]],
) -> list[dict[str, object]]:
    response = client.post(
        f"/projects/{project_id}/literature/{literature_id}/chunks",
        json={"chunks": chunks},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _with_contents(client: TestClient, name: str) -> tuple[str, dict[str, object]]:
    project_id = _project(client, name)
    model = client.post(f"/projects/{project_id}/models", json=_MODEL)
    assert model.status_code == 201, model.text
    settings = client.patch(
        f"/projects/{project_id}/settings",
        json={
            "question_prompt": "请根据文本生成 {{count}} 个问题。{{text}}",
            "question_language": "zh",
        },
    )
    assert settings.status_code == 200, settings.text
    imported = _imported(client, project_id)
    chunks = _uploaded(
        client,
        project_id,
        imported["id"],
        [{"content": "给水泵启动前应检查进口压力。", "metadata": {"段落": "前言"}}],
    )
    pairs = client.put(
        f"/projects/{project_id}/literature/{imported['id']}/ga-pairs",
        json={
            "pairs": [
                {
                    "genre_title": "培训材料",
                    "genre_desc": "培训用。",
                    "audience_title": "新员工",
                    "audience_desc": "新入职。",
                    "is_active": True,
                }
            ]
        },
    )
    assert pairs.status_code == 200, pairs.text
    question = client.post(
        f"/projects/{project_id}/questions",
        json={"chunk_id": chunks[0]["id"], "text": "启动前检查什么？"},
    )
    assert question.status_code == 201, question.text
    return project_id, imported


def _count(
    database_url: str,
    sql: LiteralString,
    params: Mapping[str, object] | None = None,
) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(sql, params or {}).fetchone()
    assert row is not None
    return row[0]


def _count_for_project(
    database_url: str, sql: LiteralString, project_id: str
) -> int:
    return _count(database_url, sql, {"project_id": project_id})


def _assert_gone(
    database_url: str, project_id: str, literature_id: object
) -> None:
    assert (
        _count(
            database_url,
            "SELECT count(*) FROM project.project WHERE id = %(project_id)s",
            {"project_id": project_id},
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM literature.literature WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM literature.ga_pair WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM chunk.chunk WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM question.question WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM project.model WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM project.setting WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count(
            database_url,
            "SELECT count(*) FROM metadata.entry WHERE owner_id IN "
            "(SELECT id FROM literature.literature WHERE project_id = %(project_id)s)",
            {"project_id": project_id},
        )
        == 0
    )
    assert (
        _count(
            database_url,
            "SELECT count(*) FROM metadata.entry WHERE owner_id = %(owner_id)s",
            {"owner_id": literature_id},
        )
        == 0
    )


def test_logical_delete_hides_the_project_but_keeps_all_of_its_data(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id, imported = _with_contents(client, "逻辑删除的项目")
    keeper = _project(client, "保留的项目")
    original_id = UUID(str(imported["original_id"]))
    assert (storage_root / str(original_id)).is_file()

    deleted = client.delete(f"/projects/{project_id}")

    assert deleted.status_code == 204
    assert deleted.content == b""
    # 项目从所有接口里消失：单个、列表和每个子资源都是 404；别的项目不受影响。
    assert client.get(f"/projects/{project_id}").status_code == 404
    assert client.get(f"/projects/{keeper}").status_code == 200
    listed = client.get("/projects").json()
    assert [item["id"] for item in listed["items"]] == [keeper]
    assert listed["total"] == 1
    for path in (
        f"/projects/{project_id}/settings",
        f"/projects/{project_id}/models",
        f"/projects/{project_id}/literature",
        f"/projects/{project_id}/chunks",
        f"/projects/{project_id}/questions",
        f"/projects/{project_id}/literature/{imported['id']}/ga-pairs",
    ):
        hidden = client.get(path)
        assert hidden.status_code == 404, path
        assert hidden.json() == {"detail": f"project {project_id} was not found"}, path

    # 只打了删除标记：项目行、内容、metadata 和原件都还在。
    assert (
        _count(
            database_url,
            "SELECT count(*) FROM project.project"
            " WHERE id = %(project_id)s AND deleted_at IS NOT NULL",
            {"project_id": project_id},
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM literature.literature WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM literature.ga_pair WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM chunk.chunk WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM question.question WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM project.model WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM project.setting WHERE project_id = %(project_id)s",
            project_id,
        )
        == 2
    )
    assert _count(database_url, "SELECT count(*) FROM metadata.entry") == 2
    assert _count(database_url, "SELECT count(*) FROM file.stored_object") == 1
    assert (storage_root / str(original_id)).is_file()

    # 逻辑删除过的项目再普通删一次还是 404。
    again = client.delete(f"/projects/{project_id}")
    assert again.status_code == 404

    # force_del 能按编号把已经逻辑删除的项目清干净。
    forced = client.delete(
        f"/projects/{project_id}", params={"force_del": "true"}
    )
    assert forced.status_code == 204
    assert forced.content == b""
    _assert_gone(database_url, project_id, imported["id"])
    assert _count(database_url, "SELECT count(*) FROM metadata.entry") == 0
    assert _count(database_url, "SELECT count(*) FROM file.stored_object") == 0
    assert not (storage_root / str(original_id)).exists()


def test_force_delete_removes_everything_under_the_project_and_nothing_else(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    doomed, doomed_literature = _with_contents(client, "要删的项目")
    keeper = _project(client, "保留的项目")
    keeper_literature = _imported(
        client, keeper, name="线路巡视记录", metadata='{"来源": "电网"}'
    )
    _uploaded(
        client,
        keeper,
        keeper_literature["id"],
        [{"content": "线路巡视要两人同行。", "metadata": {"段落": "安全"}}],
    )

    doomed_original = UUID(str(doomed_literature["original_id"]))
    keeper_original = UUID(str(keeper_literature["original_id"]))
    assert (storage_root / str(doomed_original)).is_file()
    assert (storage_root / str(keeper_original)).is_file()
    assert _count(database_url, "SELECT count(*) FROM file.stored_object") == 2

    deleted = client.delete(f"/projects/{doomed}", params={"force_del": "true"})

    assert deleted.status_code == 204
    assert deleted.content == b""
    missing = client.get(f"/projects/{doomed}")
    assert missing.status_code == 404
    assert missing.json() == {"detail": f"project {doomed} was not found"}
    listed = client.get("/projects").json()
    assert [item["id"] for item in listed["items"]] == [keeper]
    assert listed["total"] == 1

    _assert_gone(database_url, doomed, doomed_literature["id"])
    assert _count(database_url, "SELECT count(*) FROM file.stored_object") == 1
    assert _count(database_url, "SELECT count(*) FROM metadata.entry") == 2
    assert not (storage_root / str(doomed_original)).exists()
    assert (storage_root / str(keeper_original)).is_file()

    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM literature.literature WHERE project_id = %(project_id)s",
            keeper,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM chunk.chunk WHERE project_id = %(project_id)s",
            keeper,
        )
        == 1
    )
    assert (
        _count(
            database_url,
            "SELECT count(*) FROM metadata.entry WHERE owner_id = %(owner_id)s",
            {"owner_id": keeper_literature["id"]},
        )
        == 1
    )
    assert client.get(f"/projects/{keeper}").json()["literature_count"] == 1


def test_force_delete_removes_chunks_kept_after_literature_deletion(
    client: TestClient, database_url: str, storage_root: Path
) -> None:
    project_id = _project(client, "先留块再删项目")
    imported = _imported(client, project_id)
    chunks = _uploaded(
        client,
        project_id,
        imported["id"],
        [{"content": "留着的一块。", "metadata": {"段落": "前言"}}],
    )
    question = client.post(
        f"/projects/{project_id}/questions",
        json={"chunk_id": chunks[0]["id"], "text": "这块讲什么？"},
    )
    assert question.status_code == 201, question.text
    original_id = UUID(str(imported["original_id"]))
    assert (storage_root / str(original_id)).is_file()

    kept = client.delete(
        f"/projects/{project_id}/literature/{imported['id']}",
        params={"keep_chunks": "true"},
    )
    assert kept.status_code == 204
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM chunk.chunk WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM question.question WHERE project_id = %(project_id)s",
            project_id,
        )
        == 1
    )
    assert not (storage_root / str(original_id)).exists()

    deleted = client.delete(
        f"/projects/{project_id}", params={"force_del": "true"}
    )

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM chunk.chunk WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert (
        _count_for_project(
            database_url,
            "SELECT count(*) FROM question.question WHERE project_id = %(project_id)s",
            project_id,
        )
        == 0
    )
    assert _count(database_url, "SELECT count(*) FROM metadata.entry") == 0
    assert client.get(f"/projects/{project_id}").status_code == 404


def test_deleting_a_missing_project_is_not_found_and_bad_parameters_are_rejected(
    client: TestClient,
) -> None:
    missing = str(uuid4())

    response = client.delete(f"/projects/{missing}")
    assert response.status_code == 404
    assert response.json() == {"detail": f"project {missing} was not found"}

    forced = client.delete(f"/projects/{missing}", params={"force_del": "true"})
    assert forced.status_code == 404
    assert forced.json() == {"detail": f"project {missing} was not found"}

    bad_id = client.delete("/projects/not-a-uuid")
    assert bad_id.status_code == 422
    assert isinstance(bad_id.json()["detail"], list)

    bad_force = client.delete(f"/projects/{missing}", params={"force_del": "maybe"})
    assert bad_force.status_code == 422
    assert isinstance(bad_force.json()["detail"], list)


def test_logically_deleting_an_empty_project_works(client: TestClient) -> None:
    project_id = _project(client, "空项目")

    deleted = client.delete(f"/projects/{project_id}", params={"force_del": "false"})

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(f"/projects/{project_id}").status_code == 404
    assert client.get("/projects").json()["total"] == 0


def test_force_deleting_an_empty_project_works(client: TestClient) -> None:
    project_id = _project(client, "空项目")

    deleted = client.delete(f"/projects/{project_id}", params={"force_del": "true"})

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(f"/projects/{project_id}").status_code == 404
