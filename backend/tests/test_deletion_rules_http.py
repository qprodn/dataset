from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import psycopg
from fastapi.testclient import TestClient

_HAS_QUESTIONS = "literature has chunks with questions; delete the questions first"


def test_deleting_literature_with_a_questioned_chunk_is_rejected(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunks = _chunks(
        client, project_id, literature_id, ["第一块。", "第二块。"]
    )
    question = _question(client, project_id, chunks[0]["id"], "给水泵怎么启动？")

    deleted = client.delete(f"/projects/{project_id}/literature/{literature_id}")

    assert deleted.status_code == 422
    assert deleted.json()["detail"] == _HAS_QUESTIONS
    # 文献、块、问题都还在。
    assert client.get(f"/projects/{project_id}/literature/{literature_id}").status_code == 200
    assert client.get(_chunks_url(project_id, literature_id)).json() == chunks
    listed = client.get(f"/projects/{project_id}/questions").json()["items"]
    assert [item["id"] for item in listed] == [question["id"]]
    assert _chunk_rows(database_url, UUID(literature_id)) == [
        ("第一块。"),
        ("第二块。"),
    ]

    # 删掉问题之后重试成功。
    assert (
        client.delete(f"/projects/{project_id}/questions/{question['id']}").status_code
        == 204
    )
    assert client.delete(f"/projects/{project_id}/literature/{literature_id}").status_code == 204
    assert _chunk_rows(database_url, UUID(literature_id)) == []


def test_keeping_chunks_keeps_questions_and_clears_their_ga_pair(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    chunks = _chunks(client, project_id, literature_id, ["一块。"])
    pair = _ga_pair(client, project_id, literature_id)
    question = _question(client, project_id, chunks[0]["id"], "给水泵怎么启动？")
    _link_question_to_pair(database_url, question["id"], pair["id"])

    deleted = client.delete(
        f"/projects/{project_id}/literature/{literature_id}",
        params={"keep_chunks": "true"},
    )

    assert deleted.status_code == 204
    assert client.get(f"/projects/{project_id}/literature/{literature_id}").status_code == 404
    # 文献 metadata 和 GA 对都没留下。
    assert _literature_metadata_rows(database_url, UUID(literature_id)) == 0
    assert _ga_pair_rows(database_url, UUID(literature_id)) == 0
    # 块和问题还在，问题上的 GA 归属清空（对随文献删了）。
    assert _chunk_rows(database_url, UUID(literature_id)) == [("一块。")]
    assert _question_ga_pair(database_url, UUID(str(question["id"]))) is None
    listed = client.get(f"/projects/{project_id}/questions").json()["items"]
    assert [item["id"] for item in listed] == [question["id"]]
    assert listed[0]["ga_pair"] is None
    assert listed[0]["literature_name"] is None


def test_deleting_literature_without_questions_also_removes_its_ga_pairs(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    _chunks(client, project_id, literature_id, ["一块。"])
    _ga_pair(client, project_id, literature_id)

    deleted = client.delete(f"/projects/{project_id}/literature/{literature_id}")

    assert deleted.status_code == 204
    assert _ga_pair_rows(database_url, UUID(literature_id)) == 0
    assert _chunk_rows(database_url, UUID(literature_id)) == []


def test_reuploading_chunks_over_questioned_old_chunks_is_rejected(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    old = _chunks(client, project_id, literature_id, ["旧块一。", "旧块二。"])
    question = _question(client, project_id, old[1]["id"], "旧块上的问题？")

    response = _upload(client, project_id, literature_id, ["新块。"])

    assert response.status_code == 422
    assert response.json()["detail"] == _HAS_QUESTIONS
    # 旧的批次原样保留，问题还在。
    assert client.get(_chunks_url(project_id, literature_id)).json() == old
    assert _chunk_rows(database_url, UUID(literature_id)) == [("旧块一。"), ("旧块二。")]
    listed = client.get(f"/projects/{project_id}/questions").json()["items"]
    assert [item["id"] for item in listed] == [question["id"]]

    # 删掉问题之后重传成功。
    assert (
        client.delete(f"/projects/{project_id}/questions/{question['id']}").status_code
        == 204
    )
    uploaded = _upload(client, project_id, literature_id, ["新块。"])
    assert uploaded.status_code == 201
    assert [item["content"] for item in uploaded.json()] == ["新块。"]


def test_concurrent_uploads_cannot_replace_questioned_chunks(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client)
    literature_id = _literature(client, project_id, "给水泵运行规程")
    old = _chunks(client, project_id, literature_id, ["旧块。"])
    question = _question(client, project_id, old[0]["id"], "旧块上的问题？")

    def upload(_: int):
        return _upload(client, project_id, literature_id, ["并发新块。"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(upload, range(2)))

    assert [response.status_code for response in responses] == [422, 422]
    assert [response.json()["detail"] for response in responses] == [
        _HAS_QUESTIONS,
        _HAS_QUESTIONS,
    ]
    # 两个上传都没有覆盖掉带问题的旧批次。
    assert client.get(_chunks_url(project_id, literature_id)).json() == old
    assert _chunk_rows(database_url, UUID(literature_id)) == [("旧块。")]
    assert _question_exists(database_url, UUID(str(question["id"])))


def test_deleting_another_projects_literature_is_not_found(client: TestClient) -> None:
    owner = _project(client, "电厂规程问答")
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, other, "给水泵运行规程")

    deleted = client.delete(f"/projects/{owner}/literature/{literature_id}")

    assert deleted.status_code == 404
    assert deleted.json()["detail"] == f"literature {literature_id} was not found"
    assert client.get(f"/projects/{other}/literature/{literature_id}").status_code == 200


def test_reuploading_into_another_projects_literature_is_not_found(
    client: TestClient,
) -> None:
    owner = _project(client, "电厂规程问答")
    other = _project(client, "电网检修记录")
    literature_id = _literature(client, other, "给水泵运行规程")
    _chunks(client, other, literature_id, ["旧块。"])

    response = _upload(client, owner, literature_id, ["新块。"])

    assert response.status_code == 404
    assert response.json()["detail"] == f"literature {literature_id} was not found"
    assert [
        item["content"] for item in client.get(_chunks_url(other, literature_id)).json()
    ] == ["旧块。"]


def _project(client: TestClient, name: str = "电厂规程问答") -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201
    project_id: str = created.json()["id"]
    return project_id


def _literature(client: TestClient, project_id: str, name: str) -> str:
    imported = client.post(
        f"/projects/{project_id}/literature",
        data={"name": name, "metadata": '{"年份": "2021"}'},
        files={"original": ("a.txt", b"pump text", "application/octet-stream")},
    )
    assert imported.status_code == 201
    literature_id: str = imported.json()["id"]
    return literature_id


def _chunks_url(project_id: str, literature_id: str) -> str:
    return f"/projects/{project_id}/literature/{literature_id}/chunks"


def _chunks(
    client: TestClient, project_id: str, literature_id: str, contents: Sequence[str]
) -> list[dict[str, object]]:
    response = _upload(client, project_id, literature_id, contents)
    assert response.status_code == 201, response.text
    chunks: list[dict[str, object]] = response.json()
    return chunks


def _upload(
    client: TestClient, project_id: str, literature_id: str, contents: Sequence[str]
):
    return client.post(
        _chunks_url(project_id, literature_id),
        json={"chunks": [{"content": content} for content in contents]},
    )


def _question(
    client: TestClient, project_id: str, chunk_id: object, text: str
) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/questions", json={"chunk_id": chunk_id, "text": text}
    )
    assert response.status_code == 201, response.text
    question: dict[str, object] = response.json()
    return question


def _ga_pair(
    client: TestClient, project_id: str, literature_id: str
) -> dict[str, object]:
    response = client.put(
        f"/projects/{project_id}/literature/{literature_id}/ga-pairs",
        json={
            "pairs": [
                {
                    "genre_title": "培训材料",
                    "audience_title": "新员工",
                    "is_active": True,
                }
            ]
        },
    )
    assert response.status_code == 200, response.text
    pair: dict[str, object] = response.json()[0]
    return pair


def _link_question_to_pair(
    database_url: str, question_id: object, ga_pair_id: object
) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "UPDATE question.question SET ga_pair_id = %s WHERE id = %s",
            (ga_pair_id, question_id),
        )


def _chunk_rows(database_url: str, literature_id: UUID) -> list[str]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        rows = connection.execute(
            "SELECT content FROM chunk.chunk WHERE literature_id = %(id)s ORDER BY id",
            {"id": literature_id},
        ).fetchall()
    return [row[0] for row in rows]


def _literature_metadata_rows(database_url: str, literature_id: UUID) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'literature' AND owner_id = %(id)s
            """,
            {"id": literature_id},
        ).fetchone()
    assert row is not None
    return int(row[0])


def _ga_pair_rows(database_url: str, literature_id: UUID) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT count(*) FROM literature.ga_pair WHERE literature_id = %(id)s",
            {"id": literature_id},
        ).fetchone()
    assert row is not None
    return int(row[0])


def _question_ga_pair(database_url: str, question_id: UUID) -> UUID | None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT ga_pair_id FROM question.question WHERE id = %(id)s",
            {"id": question_id},
        ).fetchone()
    assert row is not None
    ga_pair_id = row[0]
    assert ga_pair_id is None or isinstance(ga_pair_id, UUID)
    return ga_pair_id


def _question_exists(database_url: str, question_id: UUID) -> bool:
    with psycopg.connect(database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT 1 FROM question.question WHERE id = %(id)s",
            {"id": question_id},
        ).fetchone()
    return row is not None
