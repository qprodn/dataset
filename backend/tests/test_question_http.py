import time
from collections.abc import Sequence
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient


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
    assert response.status_code == 201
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


def _create_question(
    client: TestClient, project_id: str, chunk_id: object, text: str
) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/questions", json={"chunk_id": chunk_id, "text": text}
    )
    assert response.status_code == 201, response.text
    question: dict[str, object] = response.json()
    return question


def _set_ga_pair(
    database_url: str, project_id: str, literature_id: str
) -> tuple[str, str, str]:
    pair_id = str(uuid4())
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            """
            INSERT INTO literature.ga_pair (
                id, project_id, literature_id, pair_number,
                genre_title, genre_desc, audience_title, audience_desc,
                is_active, created_at, updated_at
            ) VALUES (%s, %s, %s, 1, '培训材料', '讲操作', '新员工', '刚入厂', true, now(), now())
            """,
            (pair_id, project_id, literature_id),
        )
    return pair_id, "培训材料", "新员工"


def test_create_and_list_questions_newest_last(client: TestClient) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["给水泵启动前应检查进口压力。"])[0]

    first = _create_question(
        client, project_id, chunk["id"], "  给水泵启动前要检查什么？  "
    )
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证后建的 id 一定更大
    second = _create_question(client, project_id, chunk["id"], "启动后要运行多久？")

    assert first["text"] == "给水泵启动前要检查什么？"
    assert first["ga_pair"] is None
    assert first["source_name"] == "给水泵运行规程"
    assert first["literature_name"] == "给水泵运行规程"
    assert first["project_id"] == project_id
    assert first["chunk_id"] == chunk["id"]

    listed = client.get(f"/projects/{project_id}/questions")

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [
        first["id"],
        second["id"],
    ]
    assert listed.json()["total"] == 2
    assert listed.json()["items"][0] == first


def test_list_filters_by_literature_chunk_and_text(client: TestClient) -> None:
    project_id = _project(client)
    first_literature = _literature(client, project_id, "给水泵运行规程")
    second_literature = _literature(client, project_id, "电网检修记录")
    first_chunk = _chunks(client, project_id, first_literature, ["泵的正文。"])[0]
    second_chunk = _chunks(client, project_id, second_literature, ["电网的正文。"])[0]
    pump = _create_question(client, project_id, first_chunk["id"], "给水泵怎么启动？")
    grid = _create_question(client, project_id, second_chunk["id"], "线路怎么检修？")

    by_literature = client.get(
        f"/projects/{project_id}/questions",
        params={"literature_id": second_literature},
    )
    by_chunk = client.get(
        f"/projects/{project_id}/questions",
        params={"chunk_id": str(first_chunk["id"])},
    )
    by_text = client.get(f"/projects/{project_id}/questions", params={"q": "检修"})
    combined = client.get(
        f"/projects/{project_id}/questions",
        params={"literature_id": first_literature, "q": "启动"},
    )

    assert [item["id"] for item in by_literature.json()["items"]] == [grid["id"]]
    assert [item["id"] for item in by_chunk.json()["items"]] == [pump["id"]]
    assert [item["id"] for item in by_text.json()["items"]] == [grid["id"]]
    assert [item["id"] for item in combined.json()["items"]] == [pump["id"]]
    assert by_text.json()["total"] == 1
    assert client.get(
        f"/projects/{project_id}/questions", params={"q": "没有这句"}
    ).json()["items"] == []


def test_list_pages_in_id_order(client: TestClient) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    created = []
    for index in range(3):
        created.append(
            _create_question(client, project_id, chunk["id"], f"问题 {index}？")["id"]
        )
        time.sleep(0.002)

    first = client.get(
        f"/projects/{project_id}/questions", params={"page_size": 2}
    ).json()
    second = client.get(
        f"/projects/{project_id}/questions", params={"page": 2, "page_size": 2}
    ).json()

    assert [item["id"] for item in first["items"]] == created[:2]
    assert [item["id"] for item in second["items"]] == created[2:]
    assert first["total"] == second["total"] == 3


def test_a_question_shows_its_ga_pair(client: TestClient, database_url: str) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pair_id, genre, audience = _set_ga_pair(database_url, project_id, literature_id)
    question = _create_question(client, project_id, chunk["id"], "问题？")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE question.question SET ga_pair_id = %s WHERE id = %s",
            (pair_id, question["id"]),
        )

    listed = client.get(f"/projects/{project_id}/questions").json()["items"]

    assert listed[0]["ga_pair"] == {
        "id": pair_id,
        "genre_title": genre,
        "audience_title": audience,
    }


def test_question_keeps_the_source_name_after_the_literature_is_deleted(
    client: TestClient,
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    question = _create_question(client, project_id, chunk["id"], "问题？")

    deleted = client.delete(
        f"/projects/{project_id}/literature/{literature_id}",
        params={"keep_chunks": "true"},
    )

    assert deleted.status_code == 204
    listed = client.get(f"/projects/{project_id}/questions").json()["items"]
    assert listed[0]["id"] == question["id"]
    assert listed[0]["source_name"] == "给水泵运行规程"
    assert listed[0]["literature_name"] is None


def test_create_question_validation(client: TestClient) -> None:
    owner = _project(client)
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, owner, "给水泵运行规程")
    chunk = _chunks(client, owner, literature_id, ["正文。"])[0]
    other_literature = _literature(client, other, "电网检修记录")
    other_chunk = _chunks(client, other, other_literature, ["别的正文。"])[0]

    blank = client.post(
        f"/projects/{owner}/questions", json={"chunk_id": chunk["id"], "text": "  "}
    )
    foreign_chunk = client.post(
        f"/projects/{owner}/questions",
        json={"chunk_id": other_chunk["id"], "text": "问题？"},
    )
    missing_project = client.post(
        f"/projects/{uuid4()}/questions", json={"chunk_id": chunk["id"], "text": "问题？"}
    )

    assert blank.status_code == 422
    assert blank.json()["detail"] == "text is required"
    assert foreign_chunk.status_code == 404
    assert foreign_chunk.json()["detail"] == f"chunk {other_chunk['id']} was not found"
    assert missing_project.status_code == 404

    first = _create_question(client, owner, chunk["id"], "同一个问题？")
    second = _create_question(client, owner, chunk["id"], "同一个问题？")
    assert first["id"] != second["id"]


def test_update_a_question_changes_only_the_text(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pair_id, _, _ = _set_ga_pair(database_url, project_id, literature_id)
    question = _create_question(client, project_id, chunk["id"], "原来的问题？")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE question.question SET ga_pair_id = %s WHERE id = %s",
            (pair_id, question["id"]),
        )

    updated = client.patch(
        f"/projects/{project_id}/questions/{question['id']}",
        json={"text": "  改后的问题？ "},
    )
    blank = client.patch(
        f"/projects/{project_id}/questions/{question['id']}", json={"text": " "}
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["text"] == "改后的问题？"
    assert updated.json()["ga_pair"]["id"] == pair_id
    assert blank.status_code == 422
    assert blank.json()["detail"] == "text is required"


def test_question_mutations_are_scoped_to_the_project(client: TestClient) -> None:
    owner = _project(client)
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, owner, "给水泵运行规程")
    chunk = _chunks(client, owner, literature_id, ["正文。"])[0]
    question = _create_question(client, owner, chunk["id"], "问题？")

    patched = client.patch(
        f"/projects/{other}/questions/{question['id']}", json={"text": "改？"}
    )
    deleted = client.delete(f"/projects/{other}/questions/{question['id']}")

    assert patched.status_code == 404
    assert patched.json()["detail"] == f"question {question['id']} was not found"
    assert deleted.status_code == 404


def test_delete_a_question(client: TestClient) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    question = _create_question(client, project_id, chunk["id"], "问题？")

    deleted = client.delete(f"/projects/{project_id}/questions/{question['id']}")

    assert deleted.status_code == 204
    assert client.get(f"/projects/{project_id}/questions").json()["items"] == []
    assert (
        client.delete(f"/projects/{project_id}/questions/{question['id']}").status_code
        == 404
    )


def test_project_chunk_list_counts_questions_and_names_the_literature(
    client: TestClient,
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    first, second = _chunks(
        client, project_id, literature_id, ["第一块正文。", "第二块正文。"]
    )
    _create_question(client, project_id, first["id"], "第一块的问题？")

    listed = client.get(f"/projects/{project_id}/chunks")

    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    items = listed.json()["items"]
    assert [item["id"] for item in items] == [first["id"], second["id"]]
    assert items[0]["question_count"] == 1
    assert items[1]["question_count"] == 0
    assert items[0]["literature_name"] == "给水泵运行规程"
    assert items[0]["source_name"] == "给水泵运行规程"
    assert items[0]["metadata"] == {}
    assert "content" in items[0]


def test_project_chunk_list_filters(client: TestClient) -> None:
    project_id = _project(client)
    first_literature = _literature(client, project_id, "给水泵运行规程")
    second_literature = _literature(client, project_id, "电网检修记录")
    first_chunk = _chunks(client, project_id, first_literature, ["泵正文。"])[0]
    second_chunk = _chunks(client, project_id, second_literature, ["网正文。"])[0]
    _create_question(client, project_id, first_chunk["id"], "问题？")

    without = client.get(
        f"/projects/{project_id}/chunks", params={"has_questions": "false"}
    )
    with_questions = client.get(
        f"/projects/{project_id}/chunks", params={"has_questions": "true"}
    )
    by_literature = client.get(
        f"/projects/{project_id}/chunks", params={"literature_id": second_literature}
    )

    assert [item["id"] for item in without.json()["items"]] == [second_chunk["id"]]
    assert [item["id"] for item in with_questions.json()["items"]] == [first_chunk["id"]]
    assert [item["id"] for item in by_literature.json()["items"]] == [second_chunk["id"]]


def test_project_chunk_list_groups_by_literature_then_id(client: TestClient) -> None:
    project_id = _project(client)
    first_literature = _literature(client, project_id, "给水泵运行规程")
    second_literature = _literature(client, project_id, "电网检修记录")
    first = _chunks(client, project_id, first_literature, ["泵一。", "泵二。"])
    second = _chunks(client, project_id, second_literature, ["网一。"])
    expected = [item["id"] for item in first + second]
    if second_literature < first_literature:
        expected = [second[0]["id"]] + [item["id"] for item in first]

    listed = client.get(f"/projects/{project_id}/chunks").json()

    assert [item["id"] for item in listed["items"]] == expected
    assert listed["total"] == 3


def test_project_chunk_list_keeps_chunks_of_a_deleted_literature(
    client: TestClient,
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    client.delete(
        f"/projects/{project_id}/literature/{literature_id}",
        params={"keep_chunks": "true"},
    )

    listed = client.get(f"/projects/{project_id}/chunks").json()["items"]

    assert listed[0]["id"] == chunk["id"]
    assert listed[0]["literature_name"] is None
    assert listed[0]["source_name"] == "给水泵运行规程"


def test_project_chunk_list_pages_and_rejects_a_missing_project(
    client: TestClient,
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunks = _chunks(client, project_id, literature_id, ["一。", "二。", "三。"])

    first = client.get(f"/projects/{project_id}/chunks", params={"page_size": 2}).json()
    second = client.get(
        f"/projects/{project_id}/chunks", params={"page": 2, "page_size": 2}
    ).json()
    missing = client.get(f"/projects/{uuid4()}/chunks")

    assert [item["id"] for item in first["items"]] == [
        chunks[0]["id"],
        chunks[1]["id"],
    ]
    assert [item["id"] for item in second["items"]] == [chunks[2]["id"]]
    assert first["total"] == 3
    assert missing.status_code == 404


def test_a_deleted_ga_pair_displays_as_empty(client: TestClient, database_url: str) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunk = _chunks(client, project_id, literature_id, ["正文。"])[0]
    pair_id, _, _ = _set_ga_pair(database_url, project_id, literature_id)
    question = _create_question(client, project_id, chunk["id"], "问题？")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE question.question SET ga_pair_id = %s WHERE id = %s",
            (pair_id, question["id"]),
        )
        connection.execute("DELETE FROM literature.ga_pair WHERE id = %s", (pair_id,))

    listed = client.get(f"/projects/{project_id}/questions").json()["items"]

    assert listed[0]["ga_pair"] is None
