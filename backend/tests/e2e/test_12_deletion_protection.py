"""删除和重传的保护：旧块上还有问题时，删文献和整组重传都要被拦住。不调模型。"""

from collections.abc import Sequence

from .client import describe
from .storage import Storage
from .workspace import Case, Json, Workspace

_HAS_QUESTIONS = "literature has chunks with questions; delete the questions first"


def _uploaded(
    workspace: Workspace, literature_id: str, contents: Sequence[str]
) -> list[Json]:
    response = workspace.api.post(
        workspace.chunks_path(literature_id),
        json={"chunks": [{"content": content} for content in contents]},
    )
    workspace.api.expect(response, 201)
    return response.json()


def test_deleting_literature_with_questions_is_rejected_until_the_questions_are_gone(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    chunks = _uploaded(
        workspace, literature_id, ["第一块正文。", "第二块正文。"]
    )
    asked = case.question(chunks[1]["id"], "第二块上的问题？")

    rejected = workspace.api.delete(workspace.one_path(literature_id))
    assert rejected.status_code == 422, describe(rejected)
    assert rejected.json() == {"detail": _HAS_QUESTIONS}

    # 文献、块和问题都还在。
    workspace.api.expect(workspace.api.get(workspace.one_path(literature_id)), 200)
    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()
    assert [item["id"] for item in listed] == [chunk["id"] for chunk in chunks]
    assert [item["id"] for item in workspace.questions(literature_id=literature_id)] == [
        asked["id"]
    ]
    if optional_storage is not None:
        assert optional_storage.literature_row(literature_id) is not None
        assert [row[1] for row in optional_storage.chunk_rows(literature_id)] == [
            "第一块正文。",
            "第二块正文。",
        ]
        assert [row.id for row in optional_storage.question_rows(literature_id)] == [
            asked["id"]
        ]

    workspace.api.expect(workspace.api.delete(workspace.question_path(asked["id"])), 204)
    workspace.deleted(literature_id)

    missing = workspace.api.get(workspace.one_path(literature_id))
    assert missing.status_code == 404, describe(missing)
    assert workspace.questions(literature_id=literature_id) == []
    if optional_storage is not None:
        assert optional_storage.literature_row(literature_id) is None
        assert optional_storage.chunk_rows(literature_id) == []
        assert optional_storage.question_rows(literature_id) == []


def test_reuploading_chunks_over_questioned_chunks_is_rejected_until_questions_are_gone(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    old = _uploaded(workspace, literature_id, ["旧块一。", "旧块二。"])
    asked = case.question(old[0]["id"], "旧块上的问题？")

    rejected = workspace.api.post(
        workspace.chunks_path(literature_id),
        json={"chunks": [{"content": "新块。"}]},
    )
    assert rejected.status_code == 422, describe(rejected)
    assert rejected.json() == {"detail": _HAS_QUESTIONS}

    still_there = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()
    assert [item["id"] for item in still_there] == [chunk["id"] for chunk in old]
    assert [item["id"] for item in workspace.questions(literature_id=literature_id)] == [
        asked["id"]
    ]
    if optional_storage is not None:
        assert [row[1] for row in optional_storage.chunk_rows(literature_id)] == [
            "旧块一。",
            "旧块二。",
        ]
        assert [row.id for row in optional_storage.question_rows(literature_id)] == [
            asked["id"]
        ]

    workspace.api.expect(workspace.api.delete(workspace.question_path(asked["id"])), 204)
    new = _uploaded(workspace, literature_id, ["新块。"])

    assert [item["content"] for item in new] == ["新块。"]
    for chunk in old:
        gone = workspace.api.get(workspace.chunk_path(literature_id, chunk["id"]))
        assert gone.status_code == 404, describe(gone)
    assert workspace.questions(literature_id=literature_id) == []
    if optional_storage is not None:
        assert [row[1] for row in optional_storage.chunk_rows(literature_id)] == [
            "新块。"
        ]
        assert optional_storage.question_rows(literature_id) == []
