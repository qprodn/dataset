"""文本块：整批上传、列表、取单块、重传覆盖；删除文献默认连带删块，也可以选择保留。

保留块用例（keep_chunks=true）会在测试项目的库里留下几行永久死行：保留的块本期
没有任何清除路径，这是接受的代价。没有存储配置时该用例退化为纯 HTTP 行为断言。
"""

from collections.abc import Sequence

from .checks import patched
from .client import describe
from .storage import Storage
from .workspace import Case, Json, Workspace


def _upload(workspace: Workspace, literature_id: str, chunks: Sequence[object]):
    return workspace.api.post(
        workspace.chunks_path(literature_id), json={"chunks": chunks}
    )


def _uploaded(
    workspace: Workspace, literature_id: str, chunks: Sequence[object]
) -> list[Json]:
    response = _upload(workspace, literature_id, chunks)
    workspace.api.expect(response, 201)
    return response.json()


def test_upload_lists_and_gets_chunks_round_trip(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    chunks = _uploaded(
        workspace,
        literature_id,
        [
            {"content": "给水泵启动前应检查进口压力。", "metadata": {"段落": "前言"}},
            {"content": "启动后运行 10 分钟无异音。"},
            {"content": "每年校验一次压力表。"},
        ],
    )

    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()

    assert listed == chunks
    ids = [str(item["id"]) for item in listed]
    assert ids == sorted(ids)
    assert {item["source_name"] for item in listed} == {case.name()}
    assert {item["project_id"] for item in listed} == {workspace.project_id}
    assert {item["literature_id"] for item in listed} == {literature_id}

    one = workspace.api.expect(
        workspace.api.get(workspace.chunk_path(literature_id, chunks[0]["id"])), 200
    )
    assert one.json() == chunks[0]


def test_reupload_replaces_the_batch(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "给水泵运行规程.txt", b"pump text")
    literature_id = imported["id"]
    first = _uploaded(
        workspace, literature_id, [{"content": f"第一版第 {i} 块。"} for i in range(3)]
    )

    second = _uploaded(
        workspace, literature_id, [{"content": f"第二版第 {i} 块。"} for i in range(2)]
    )

    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()

    assert listed == second
    for item in first:
        one = workspace.api.get(workspace.chunk_path(literature_id, item["id"]))
        assert one.status_code == 404, describe(one)
        assert one.json() == {"detail": f"chunk {item['id']} was not found"}


def test_chunk_routes_of_a_missing_literature_are_not_found(
    case: Case, workspace: Workspace
) -> None:
    case.imported(case.name(), "a.txt", b"a")
    missing = "00000000-0000-7000-8000-000000000001"

    upload = _upload(workspace, missing, [{"content": "一块。"}])
    listed = workspace.api.get(workspace.chunks_path(missing))
    one = workspace.api.get(workspace.chunk_path(missing, missing))

    assert upload.status_code == 404, describe(upload)
    for response in (listed, one):
        assert response.status_code == 404, describe(response)
        assert response.json() == {"detail": f"literature {missing} was not found"}


def test_invalid_batches_are_rejected(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    literature_id = imported["id"]

    empty = _upload(workspace, literature_id, [])
    blank = _upload(workspace, literature_id, [{"content": "   "}])
    metadata = _upload(
        workspace, literature_id, [{"content": "一块。", "metadata": ["段落"]}]
    )

    assert empty.status_code == 422, describe(empty)
    assert empty.json() == {"detail": "chunks must not be empty"}
    assert blank.status_code == 422, describe(blank)
    assert blank.json() == {"detail": "content is required"}
    assert metadata.status_code == 422, describe(metadata)
    assert metadata.json() == {"detail": "metadata must be an object of strings"}


def test_source_name_keeps_the_name_recorded_at_upload(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name("before"), "a.txt", b"a")
    literature_id = imported["id"]
    _uploaded(workspace, literature_id, [{"content": "一块。"}])
    patched(workspace, literature_id, {"name": case.name("after")})

    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()

    assert [item["source_name"] for item in listed] == [case.name("before")]


def test_delete_literature_removes_its_chunks(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    literature_id = imported["id"]
    chunks = _uploaded(
        workspace, literature_id, [{"content": "一块。", "metadata": {"段落": "前言"}}]
    )

    workspace.deleted(literature_id)

    listed = workspace.api.get(workspace.chunks_path(literature_id))
    one = workspace.api.get(workspace.chunk_path(literature_id, chunks[0]["id"]))
    assert listed.status_code == 404, describe(listed)
    assert one.status_code == 404, describe(one)
    if optional_storage is not None:
        assert optional_storage.chunk_rows(literature_id) == []
        assert optional_storage.chunk_metadata_count(literature_id) == 0


def test_delete_literature_can_keep_its_chunks(
    case: Case, workspace: Workspace, optional_storage: Storage | None
) -> None:
    """保留的块本期没有清除路径，这次验证会在测试项目的库里留下几行永久死行。"""
    imported = case.imported(case.name(), "a.txt", b"a")
    literature_id = imported["id"]
    chunks = _uploaded(
        workspace, literature_id, [{"content": "一块。", "metadata": {"段落": "前言"}}]
    )

    kept = workspace.api.delete(
        workspace.one_path(literature_id), params={"keep_chunks": "true"}
    )

    assert kept.status_code == 204, describe(kept)
    listed = workspace.api.get(workspace.chunks_path(literature_id))
    one = workspace.api.get(workspace.chunk_path(literature_id, chunks[0]["id"]))
    assert listed.status_code == 404, describe(listed)
    assert one.status_code == 404, describe(one)
    if optional_storage is not None:
        assert optional_storage.chunk_rows(literature_id) == [
            (case.name(), "一块。")
        ]
        assert optional_storage.chunk_metadata_count(literature_id) == 1


def test_chunk_list_of_a_literature_without_chunks_is_empty(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")

    listed = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(imported["id"])), 200
    ).json()

    assert listed == []


def test_chunk_get_of_another_literatures_chunk_is_not_found(
    case: Case, workspace: Workspace
) -> None:
    first = case.imported(case.name("first"), "a.txt", b"a")
    second = case.imported(case.name("second"), "b.txt", b"b")
    chunks = _uploaded(workspace, first["id"], [{"content": "一块。"}])

    response = workspace.api.get(
        workspace.chunk_path(second["id"], chunks[0]["id"])
    )

    assert response.status_code == 404, describe(response)
    assert response.json() == {"detail": f"chunk {chunks[0]['id']} was not found"}
    still_there = workspace.api.expect(
        workspace.api.get(workspace.chunk_path(first["id"], chunks[0]["id"])), 200
    ).json()
    assert still_there == chunks[0]


def test_chunk_routes_of_a_missing_project_are_not_found(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    missing = "00000000-0000-7000-8000-000000000001"
    base = f"/projects/{missing}/literature/{imported['id']}"
    expected = {"detail": f"project {missing} was not found"}

    upload = workspace.api.post(
        f"{base}/chunks", json={"chunks": [{"content": "一块。"}]}
    )
    listed = workspace.api.get(f"{base}/chunks")
    one = workspace.api.get(f"{base}/chunks/{missing}")

    for response in (upload, listed, one):
        assert response.status_code == 404, describe(response)
        assert response.json() == expected
    assert workspace.api.get(workspace.chunks_path(imported["id"])).json() == []


def test_chunk_routes_under_another_project_do_not_see_the_literature(
    case: Case, workspace: Workspace, another_project_id: str
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")
    literature_id = imported["id"]
    chunks = _uploaded(workspace, literature_id, [{"content": "一块。"}])
    base = f"/projects/{another_project_id}/literature/{literature_id}"
    expected = {"detail": f"literature {literature_id} was not found"}

    upload = workspace.api.post(
        f"{base}/chunks", json={"chunks": [{"content": "另一块。"}]}
    )
    listed = workspace.api.get(f"{base}/chunks")
    one = workspace.api.get(f"{base}/chunks/{chunks[0]['id']}")

    for response in (upload, listed, one):
        assert response.status_code == 404, describe(response)
        assert response.json() == expected
    still_there = workspace.api.expect(
        workspace.api.get(workspace.chunks_path(literature_id)), 200
    ).json()
    assert still_there == chunks
