"""问题的手写增删改查和项目级块列表：问题数、筛选、按文献和块排序。不调模型。"""

from collections.abc import Sequence

from .client import describe
from .storage import Storage
from .workspace import Case, Json, Workspace


def _uploaded(
    workspace: Workspace, literature_id: str, contents: Sequence[str]
) -> list[Json]:
    response = workspace.api.post(
        workspace.chunks_path(literature_id),
        json={"chunks": [{"content": content} for content in contents]},
    )
    workspace.api.expect(response, 201)
    return response.json()


def _chunk_page(
    workspace: Workspace, literature_id: str, **params: str
) -> Json:
    query = [("literature_id", literature_id), *params.items()]
    return workspace.api.expect(
        workspace.api.get(workspace.project_chunks_path, params=query), 200
    ).json()


def test_manual_question_crud_and_project_chunk_question_counts(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    chunks = _uploaded(
        workspace,
        literature_id,
        ["给水泵启动前应检查进口压力。", "启动后运行 10 分钟无异音。"],
    )

    asked = case.question(chunks[0]["id"], "  给水泵启动前要检查什么？ ")
    assert asked["text"] == "给水泵启动前要检查什么？"
    assert asked["ga_pair"] is None
    assert asked["chunk_id"] == chunks[0]["id"]
    assert asked["project_id"] == workspace.project_id
    assert asked["source_name"] == case.name()
    assert asked["literature_name"] == case.name()

    assert [item["id"] for item in workspace.questions(literature_id=literature_id)] == [
        asked["id"]
    ]
    assert [item["id"] for item in workspace.questions(chunk_id=chunks[0]["id"])] == [
        asked["id"]
    ]
    assert [
        item["id"]
        for item in workspace.questions(literature_id=literature_id, q="检查")
    ] == [asked["id"]]
    assert workspace.questions(literature_id=literature_id, q="没有这句话") == []

    page = _chunk_page(workspace, literature_id)
    assert page["total"] == 2
    assert [item["id"] for item in page["items"]] == sorted(
        item["id"] for item in page["items"]
    )
    counts = {item["id"]: item["question_count"] for item in page["items"]}
    assert counts == {chunks[0]["id"]: 1, chunks[1]["id"]: 0}
    assert {item["literature_name"] for item in page["items"]} == {case.name()}

    with_questions = _chunk_page(workspace, literature_id, has_questions="true")
    without_questions = _chunk_page(workspace, literature_id, has_questions="false")
    assert [item["id"] for item in with_questions["items"]] == [chunks[0]["id"]]
    assert [item["id"] for item in without_questions["items"]] == [chunks[1]["id"]]

    if optional_storage is not None:
        rows = optional_storage.question_rows(literature_id)
        assert [(row.id, row.text, row.ga_pair_id) for row in rows] == [
            (asked["id"], "给水泵启动前要检查什么？", None)
        ]
        assert optional_storage.question_row(asked["id"]) is not None
        assert optional_storage.question_count_of_chunk(chunks[0]["id"]) == 1
        assert optional_storage.question_count_of_chunk(chunks[1]["id"]) == 0

    patched = workspace.api.patch(
        workspace.question_path(asked["id"]), json={"text": " 改后的问题？ "}
    )
    workspace.api.expect(patched, 200)
    assert patched.json()["text"] == "改后的问题？"
    assert patched.json()["ga_pair"] is None
    assert patched.json()["chunk_id"] == chunks[0]["id"]

    blank = workspace.api.patch(
        workspace.question_path(asked["id"]), json={"text": "   "}
    )
    assert blank.status_code == 422, describe(blank)
    assert blank.json() == {"detail": "text is required"}

    extra = workspace.api.patch(
        workspace.question_path(asked["id"]),
        json={"text": "又是问题？", "chunk_id": chunks[1]["id"]},
    )
    assert extra.status_code == 422, describe(extra)
    assert isinstance(extra.json()["detail"], list)

    deleted = workspace.api.delete(workspace.question_path(asked["id"]))
    workspace.api.expect(deleted, 204)
    assert workspace.questions(literature_id=literature_id) == []
    page = _chunk_page(workspace, literature_id)
    assert {item["question_count"] for item in page["items"]} == {0}
    if optional_storage is not None:
        assert optional_storage.question_rows(literature_id) == []
        assert optional_storage.question_row(asked["id"]) is None
        assert optional_storage.question_count_of_chunk(chunks[0]["id"]) == 0

    again = workspace.api.delete(workspace.question_path(asked["id"]))
    assert again.status_code == 404, describe(again)
    assert again.json() == {"detail": f"question {asked['id']} was not found"}


def test_question_create_rejects_a_chunk_outside_the_project(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")

    response = workspace.api.post(
        workspace.questions_path,
        json={
            "chunk_id": "00000000-0000-7000-8000-000000000001",
            "text": "块不存在时的问题？",
        },
    )

    assert response.status_code == 404, describe(response)
    assert response.json() == {
        "detail": "chunk 00000000-0000-7000-8000-000000000001 was not found"
    }
    assert workspace.questions(literature_id=imported["id"]) == []
