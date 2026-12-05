"""主流程·导入：7 种原件类型、返回的每个字段、列表和篇数、metadata 读回。"""

from datetime import timedelta
from uuid import UUID

import pytest

from .checks import when
from .workspace import Case, Workspace


@pytest.mark.parametrize(
    "filename",
    ["a.pdf", "a.doc", "a.docx", "a.txt", "a.md", "a.json", "a.jsonl", "a.PDF", "a.JSONL"],
)
def test_import_accepts_the_original_type(case: Case, filename: str) -> None:
    case.imported(case.name(), filename, b"body")


def test_import_returns_every_field(case: Case, workspace: Workspace) -> None:
    name = case.name()
    metadata = {"年份": "2021", "来源": "电厂"}

    imported = case.imported(f"  {name}  ", "pump.txt", b"pump text", metadata)

    assert set(imported) == {
        "id",
        "project_id",
        "name",
        "metadata",
        "original_id",
        "created_at",
        "updated_at",
    }
    assert imported["name"] == name
    assert imported["project_id"] == workspace.project_id
    assert imported["metadata"] == metadata
    assert UUID(imported["id"]) != UUID(imported["original_id"])
    assert when(imported["created_at"]).utcoffset() == timedelta(0)
    assert imported["updated_at"] == imported["created_at"]


def test_import_is_first_in_the_list_and_counted(case: Case, workspace: Workspace) -> None:
    before = workspace.literature_count()

    imported = case.imported(case.name(), "a.txt", b"a")

    assert workspace.search()["items"][0] == imported
    assert workspace.literature_count() == before + 1


def test_import_without_metadata_reads_back_as_an_empty_object(
    case: Case, workspace: Workspace
) -> None:
    imported = case.imported(case.name(), "a.txt", b"a")

    assert imported["metadata"] == {}
    assert workspace.detail(imported["id"])["metadata"] == {}


def test_import_keeps_every_metadata_pair(case: Case, workspace: Workspace) -> None:
    metadata = {"年份": "2021", "来源": "电厂", "密级": "内部", "language": "zh-CN"}

    imported = case.imported(case.name(), "a.txt", b"a", metadata)

    assert imported["metadata"] == metadata
    assert workspace.detail(imported["id"])["metadata"] == metadata


def test_detail_matches_the_import_response(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", b"pump text", {"年份": "2021"})

    assert workspace.detail(imported["id"]) == imported
