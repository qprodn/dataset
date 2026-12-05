from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient


def test_chunk_upload_creates_all_chunks(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]

    chunks = _uploaded(
        client,
        project_id,
        literature_id,
        [
            {"content": "给水泵启动前应检查进口压力。", "metadata": {"段落": "前言"}},
            {"content": "启动后运行 10 分钟无异音。"},
        ],
    )

    ids = [str(item["id"]) for item in chunks]
    assert ids == sorted(ids)
    for item in chunks:
        assert item["project_id"] == project_id
        assert item["literature_id"] == literature_id
        assert item["source_name"] == "给水泵运行规程"
        created_at = item["created_at"]
        assert isinstance(created_at, str)
        datetime.fromisoformat(created_at)
    with_metadata = [item for item in chunks if item["metadata"] == {"段落": "前言"}]
    assert len(with_metadata) == 1
    assert with_metadata[0]["content"] == "给水泵启动前应检查进口压力。"
    without_metadata = [
        item for item in chunks if item["content"] == "启动后运行 10 分钟无异音。"
    ]
    assert len(without_metadata) == 1
    assert without_metadata[0]["metadata"] == {}

    listed = client.get(_base(project_id, literature_id))

    assert listed.status_code == 200
    assert listed.json() == chunks


def test_chunk_upload_replaces_the_whole_batch(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    first = _uploaded(
        client,
        project_id,
        literature_id,
        [
            {"content": f"第一版第 {i} 块。", "metadata": {"批次": "一"}}
            for i in range(3)
        ],
    )

    second = _uploaded(
        client,
        project_id,
        literature_id,
        [{"content": f"第二版第 {i} 块。"} for i in range(2)],
    )

    listed = client.get(_base(project_id, literature_id)).json()
    assert listed == second
    assert [item["content"] for item in listed] == ["第二版第 0 块。", "第二版第 1 块。"]
    for item in first:
        one = client.get(f"{_base(project_id, literature_id)}/{item['id']}")
        assert one.status_code == 404
        # 旧块的文本块 metadata 行一起删掉了，没有残留。
        assert _chunk_metadata_count(database_url, UUID(str(item["id"]))) == 0
    with_metadata = [item for item in listed if item["metadata"]]
    assert with_metadata == []


def test_chunk_upload_is_idempotent_when_retransmitted(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    payload = [
        {"content": f"第 {i} 块。", "metadata": {"段落": f"{i}"}} for i in range(3)
    ]

    first = _uploaded(client, project_id, literature_id, payload)
    second = _uploaded(client, project_id, literature_id, payload)

    listed = client.get(_base(project_id, literature_id)).json()
    assert len(listed) == 3
    assert {item["content"] for item in listed} == {item["content"] for item in payload}
    # 重传是换一批，不是追加：编号重新生成，和第一批不相交。
    assert {item["id"] for item in second}.isdisjoint({item["id"] for item in first})


def test_chunk_upload_after_failed_batch_keeps_the_old_batch(
    client: TestClient,
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    first = _uploaded(client, project_id, literature_id, [{"content": "第一块。"}])

    response = _upload(
        client,
        project_id,
        literature_id,
        [{"content": "第二块。"}, {"content": "   "}],
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "content is required"
    assert client.get(_base(project_id, literature_id)).json() == first


def test_chunk_upload_into_a_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    response = _upload(client, missing, missing, [{"content": "一块。"}])

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"


def test_chunk_upload_into_a_missing_literature_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    missing = "00000000-0000-7000-8000-000000000001"

    response = _upload(client, project_id, missing, [{"content": "一块。"}])

    assert response.status_code == 404
    assert response.json()["detail"] == f"literature {missing} was not found"


def test_chunk_upload_into_another_projects_literature_is_not_found(
    client: TestClient,
) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    grid_literature = _imported(client, grid, "线路巡视记录")

    response = _upload(
        client, power_plant, grid_literature["id"], [{"content": "一块。"}]
    )

    assert response.status_code == 404
    assert response.json()["detail"] == f"literature {grid_literature['id']} was not found"
    # 电网项目里这篇文献本身不受影响，名下还是没传过块。
    assert client.get(_base(grid, grid_literature["id"])).json() == []


def test_chunk_upload_with_an_empty_batch_is_rejected(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]

    response = _upload(client, project_id, literature_id, [])

    assert response.status_code == 422
    assert response.json()["detail"] == "chunks must not be empty"
    # 顺序钉死：对不存在的文献，404 先于空数组的检查。
    missing = "00000000-0000-7000-8000-000000000001"
    absent = _upload(client, project_id, missing, [])
    assert absent.status_code == 404
    assert absent.json()["detail"] == f"literature {missing} was not found"


@pytest.mark.parametrize("content", ["", "   "])
def test_chunk_upload_with_blank_content_is_rejected(
    client: TestClient, content: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]

    response = _upload(
        client, project_id, literature_id, [{"content": "好的块。"}, {"content": content}]
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "content is required"


@pytest.mark.parametrize("metadata", [["段落"], {"段落": 1}, None])
def test_chunk_upload_with_invalid_chunk_metadata_is_rejected(
    client: TestClient, metadata: object
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]

    response = _upload(
        client, project_id, literature_id, [{"content": "一块。", "metadata": metadata}]
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "metadata must be an object of strings"


@pytest.mark.parametrize(
    "body",
    [
        {"chunks": "不是数组"},
        {"chunks": [{"metadata": {}}]},
        {"chunks": [{"content": "一块。", "别的": "x"}]},
        {"chunks": [{"content": "一块。"}], "别的": "x"},
        {"chunks": [{"content": 1}]},
    ],
)
def test_chunk_upload_rejects_malformed_bodies(
    client: TestClient, body: dict[str, object]
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]

    response = client.post(_base(project_id, literature_id), json=body)

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)


def test_chunk_upload_records_the_literature_name_at_upload_time(
    client: TestClient,
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    _uploaded(client, project_id, literature_id, [{"content": "一块。"}])

    renamed = client.patch(
        f"/projects/{project_id}/literature/{literature_id}", json={"name": "锅炉运行规程"}
    )
    assert renamed.status_code == 200

    listed = client.get(_base(project_id, literature_id)).json()
    assert [item["source_name"] for item in listed] == ["给水泵运行规程"]


def test_chunk_list_of_a_literature_without_chunks_is_empty(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")

    response = client.get(_base(project_id, imported["id"]))

    assert response.status_code == 200
    assert response.json() == []


def test_chunk_list_is_scoped_to_one_literature(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    pump = _imported(client, project_id, "给水泵运行规程")
    boiler = _imported(client, project_id, "锅炉运行规程")
    _uploaded(client, project_id, pump["id"], [{"content": "给水泵的块。"}])
    _uploaded(client, project_id, boiler["id"], [{"content": "锅炉的块。"}])

    pump_listed = client.get(_base(project_id, pump["id"])).json()
    boiler_listed = client.get(_base(project_id, boiler["id"])).json()

    assert [item["content"] for item in pump_listed] == ["给水泵的块。"]
    assert [item["content"] for item in boiler_listed] == ["锅炉的块。"]


def test_chunk_list_routes_of_a_missing_project_or_literature_are_not_found(
    client: TestClient,
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    other = _project(client, "电网检修记录")
    missing = "00000000-0000-7000-8000-000000000001"

    missing_project = client.get(_base(missing, missing))
    missing_literature = client.get(_base(project_id, missing))
    another_project = client.get(_base(other, imported["id"]))

    assert missing_project.status_code == 404
    assert missing_project.json()["detail"] == f"project {missing} was not found"
    assert missing_literature.status_code == 404
    assert missing_literature.json()["detail"] == f"literature {missing} was not found"
    assert another_project.status_code == 404
    assert another_project.json()["detail"] == f"literature {imported['id']} was not found"


def test_chunk_get_returns_one_chunk(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    chunks = _uploaded(client, project_id, literature_id, [{"content": "一块。"}])
    one = chunks[0]

    response = client.get(f"{_base(project_id, literature_id)}/{one['id']}")

    assert response.status_code == 200
    assert response.json() == one


def test_chunk_get_of_a_missing_chunk_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    missing = "00000000-0000-7000-8000-000000000001"

    response = client.get(f"{_base(project_id, imported['id'])}/{missing}")

    assert response.status_code == 404
    assert response.json()["detail"] == f"chunk {missing} was not found"


def test_chunk_get_of_another_literatures_chunk_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    pump = _imported(client, project_id, "给水泵运行规程")
    boiler = _imported(client, project_id, "锅炉运行规程")
    grid = _project(client, "电网检修记录")
    chunks = _uploaded(client, project_id, pump["id"], [{"content": "给水泵的块。"}])
    chunk_id = chunks[0]["id"]

    in_boiler = client.get(f"{_base(project_id, boiler['id'])}/{chunk_id}")
    cross_project = client.get(f"{_base(grid, pump['id'])}/{chunk_id}")

    assert in_boiler.status_code == 404
    assert in_boiler.json()["detail"] == f"chunk {chunk_id} was not found"
    assert cross_project.status_code == 404
    assert cross_project.json()["detail"] == f"literature {pump['id']} was not found"


def test_chunk_routes_with_a_non_uuid_id_are_rejected(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    chunks = _uploaded(client, project_id, imported["id"], [{"content": "一块。"}])
    chunk_id = chunks[0]["id"]

    responses = [
        client.get(
            f"/projects/not-a-uuid/literature/{imported['id']}/chunks/{chunk_id}"
        ),
        client.get(f"/projects/{project_id}/literature/not-a-uuid/chunks/{chunk_id}"),
        client.get(f"{_base(project_id, imported['id'])}/not-a-uuid"),
        client.post(
            f"/projects/not-a-uuid/literature/{imported['id']}/chunks",
            json={"chunks": [{"content": "一块。"}]},
        ),
    ]

    for response in responses:
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)


def test_chunk_delete_literature_removes_its_chunks_by_default(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    _uploaded(
        client,
        project_id,
        literature_id,
        [{"content": "一块。", "metadata": {"段落": "前言"}}],
    )

    deleted = client.delete(f"/projects/{project_id}/literature/{literature_id}")

    assert deleted.status_code == 204
    listed = client.get(_base(project_id, literature_id))
    assert listed.status_code == 404
    assert _chunk_rows(database_url, UUID(str(literature_id))) == []
    assert _chunk_metadata_rows_for_literature(
        database_url, UUID(str(literature_id))
    ) == 0


def test_chunk_delete_literature_keeps_its_chunks_when_asked(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    chunks = _uploaded(
        client,
        project_id,
        literature_id,
        [{"content": "一块。", "metadata": {"段落": "前言"}}],
    )

    deleted = client.delete(
        f"/projects/{project_id}/literature/{literature_id}",
        params={"keep_chunks": "true"},
    )

    assert deleted.status_code == 204
    # 保留的块还在库里，记着上传时的来源文献名称，块 metadata 也在。
    assert _chunk_rows(database_url, UUID(str(literature_id))) == [
        ("给水泵运行规程", "一块。")
    ]
    assert _chunk_metadata_rows_for_literature(
        database_url, UUID(str(literature_id))
    ) == 1
    # 文献没了，块的路由跟着 404，本期没有能读到保留块的接口。
    one = client.get(f"{_base(project_id, literature_id)}/{chunks[0]['id']}")
    assert one.status_code == 404
    assert one.json()["detail"] == f"literature {literature_id} was not found"


def test_chunk_delete_literature_rejects_a_non_boolean_keep_chunks(
    client: TestClient,
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")

    response = client.delete(
        f"/projects/{project_id}/literature/{imported['id']}",
        params={"keep_chunks": "maybe"},
    )

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    # 拒绝的请求没有删掉任何东西。
    assert client.get(f"/projects/{project_id}/literature/{imported['id']}").status_code == 200


def test_chunk_delete_literature_without_chunks_still_works(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")

    deleted = client.delete(f"/projects/{project_id}/literature/{imported['id']}")

    assert deleted.status_code == 204


def test_chunk_upload_into_a_deleted_literature_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程")
    literature_id = imported["id"]
    client.delete(f"/projects/{project_id}/literature/{literature_id}")

    response = _upload(client, project_id, literature_id, [{"content": "一块。"}])

    assert response.status_code == 404
    assert response.json()["detail"] == f"literature {literature_id} was not found"


def _project(client: TestClient, name: str) -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201
    return created.json()["id"]


def _imported(client: TestClient, project_id: str, name: str) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/literature",
        data={"name": name},
        files={"original": ("a.txt", b"pump text", "application/octet-stream")},
    )
    assert response.status_code == 201
    return response.json()


def _base(project_id: str, literature_id: object) -> str:
    return f"/projects/{project_id}/literature/{literature_id}/chunks"


def _upload(
    client: TestClient, project_id: str, literature_id: object, chunks: Sequence[object]
):
    return client.post(_base(project_id, literature_id), json={"chunks": chunks})


def _uploaded(
    client: TestClient, project_id: str, literature_id: object, chunks: Sequence[object]
) -> list[dict[str, object]]:
    response = _upload(client, project_id, literature_id, chunks)
    assert response.status_code == 201
    return response.json()


def _chunk_rows(database_url: str, literature_id: UUID) -> list[tuple[str, str]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT source_name, content FROM chunk.chunk WHERE literature_id = %(id)s",
            {"id": literature_id},
        ).fetchall()
    return [(row[0], row[1]) for row in rows]


def _chunk_metadata_rows_for_literature(database_url: str, literature_id: UUID) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'chunk'
              AND owner_id = ANY (SELECT id FROM chunk.chunk WHERE literature_id = %(id)s)
            """,
            {"id": literature_id},
        ).fetchone()
    assert row is not None
    return row[0]


def _chunk_metadata_count(database_url: str, chunk_id: UUID) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'chunk' AND owner_id = %(id)s
            """,
            {"id": chunk_id},
        ).fetchone()
    assert row is not None
    return row[0]
