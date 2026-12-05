"""直查存储：导入、改、删之后，库里的行和桶里的对象是不是接口说的那样。

数据库和对象存储都只读，要隧道；没有存储配置时这一组跳过。
"""

import hashlib

from .checks import patched
from .storage import LiteratureRow, Storage
from .workspace import Case, Workspace


def test_import_leaves_matching_rows_and_object(
    case: Case, workspace: Workspace, storage: Storage
) -> None:
    body = "给水泵运行规程\n".encode() * 50 + bytes(range(256))
    metadata = {"年份": "2021", "来源": "电厂", "密级": "内部"}

    imported = case.imported(case.name(), "pump.txt", body, metadata)

    assert storage.literature_row(imported["id"]) == LiteratureRow(
        project_id=workspace.project_id,
        name=imported["name"],
        original_id=imported["original_id"],
    )
    assert storage.metadata_of(imported["id"]) == metadata
    original = storage.original_record(imported["original_id"])
    assert original is not None
    assert (original.original_name, original.media_type) == ("pump.txt", "text/plain")
    assert original.size_bytes == len(body)
    assert original.sha256 == hashlib.sha256(body).hexdigest()
    assert storage.object_bytes(original.storage_key) == body


def test_import_without_metadata_leaves_no_metadata_rows(
    case: Case, storage: Storage
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")

    assert storage.literature_row(imported["id"]) is not None
    assert storage.metadata_of(imported["id"]) == {}


def test_rename_and_metadata_changes_reach_the_rows(
    case: Case, workspace: Workspace, storage: Storage
) -> None:
    imported = case.imported(
        case.name("before"), "a.txt", b"a", {"年份": "2021", "来源": "电厂"}
    )
    literature_id = imported["id"]

    patched(workspace, literature_id, {"name": case.name("after")})
    row = storage.literature_row(literature_id)
    assert row is not None
    assert row.name == case.name("after")
    assert storage.metadata_of(literature_id) == {"年份": "2021", "来源": "电厂"}

    patched(workspace, literature_id, {"metadata": {"密级": "内部"}})
    assert storage.metadata_of(literature_id) == {"密级": "内部"}

    patched(workspace, literature_id, {"metadata": {}})
    assert storage.metadata_of(literature_id) == {}
    row = storage.literature_row(literature_id)
    assert row is not None
    assert row.name == case.name("after")


def test_a_rejected_import_changes_no_table_and_no_object(
    case: Case, workspace: Workspace, storage: Storage
) -> None:
    before = storage.snapshot(workspace.project_id)

    response = case.import_literature(case.name(), "photo.png", b"png")

    assert response.status_code == 422
    assert storage.snapshot(workspace.project_id) == before


def test_delete_leaves_no_rows_and_no_object(
    case: Case, workspace: Workspace, storage: Storage
) -> None:
    imported = case.imported(case.name(), "a.txt", b"pump text", {"年份": "2021"})
    original = storage.original_record(imported["original_id"])
    assert original is not None
    assert storage.object_bytes(original.storage_key) == b"pump text"

    workspace.deleted(imported["id"])

    assert storage.literature_row(imported["id"]) is None
    assert storage.metadata_of(imported["id"]) == {}
    assert storage.original_record(imported["original_id"]) is None
    assert storage.object_bytes(original.storage_key) is None
