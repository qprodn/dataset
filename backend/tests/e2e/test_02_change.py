"""主流程·改和删：改名、整份替换 metadata、清空、没变化的修改、检索跟着变、同名两篇、大文件、删除。"""

from .checks import ids, patched, when
from .workspace import Case, Workspace

_MEGABYTE = 1024 * 1024


def test_rename_changes_only_the_name_and_updated_at(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name("before"), "a.txt", b"a", {"年份": "2021"})

    renamed = patched(workspace, imported["id"], {"name": f"  {case.name('after')}  "})

    assert renamed["name"] == case.name("after")
    assert renamed["metadata"] == {"年份": "2021"}
    assert renamed["created_at"] == imported["created_at"]
    assert renamed["original_id"] == imported["original_id"]
    assert when(renamed["updated_at"]) > when(imported["updated_at"])
    assert workspace.detail(imported["id"]) == renamed


def test_metadata_is_replaced_as_a_whole(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", b"a", {"年份": "2021", "来源": "电厂"})

    replaced = patched(workspace, imported["id"], {"metadata": {"密级": "内部"}})

    assert replaced["metadata"] == {"密级": "内部"}
    assert replaced["name"] == imported["name"]
    assert replaced["created_at"] == imported["created_at"]
    assert replaced["original_id"] == imported["original_id"]
    assert when(replaced["updated_at"]) > when(imported["updated_at"])
    assert workspace.detail(imported["id"]) == replaced


def test_an_empty_object_clears_the_metadata(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", b"a", {"年份": "2021"})

    cleared = patched(workspace, imported["id"], {"metadata": {}})

    assert cleared["metadata"] == {}
    assert cleared["name"] == imported["name"]
    assert when(cleared["updated_at"]) > when(imported["updated_at"])
    assert workspace.detail(imported["id"]) == cleared


def test_a_patch_that_changes_nothing_keeps_updated_at(case: Case, workspace: Workspace) -> None:
    imported = case.imported(case.name(), "a.txt", b"a", {"年份": "2021"})

    assert patched(workspace, imported["id"], {"name": imported["name"]}) == imported
    assert patched(workspace, imported["id"], {"metadata": {"年份": "2021"}}) == imported
    assert workspace.detail(imported["id"]) == imported


def test_search_follows_a_rename_and_a_metadata_change(case: Case, workspace: Workspace) -> None:
    tag = case.name()
    imported = case.imported(case.name("old"), "a.txt", b"a", {"批次": tag})

    patched(
        workspace,
        imported["id"],
        {"name": case.name("new"), "metadata": {"批次": f"{tag}-new"}},
    )

    assert workspace.search(name=case.name("old"))["items"] == []
    assert workspace.search(metadata=[("批次", tag)])["items"] == []
    assert ids(workspace.search(name=case.name("new"))["items"]) == [imported["id"]]
    assert ids(workspace.search(metadata=[("批次", f"{tag}-new")])["items"]) == [imported["id"]]


def test_same_named_literature_are_independent(case: Case, workspace: Workspace) -> None:
    name = case.name()
    first = case.imported(name, "a.txt", b"first", {"批次": "1"})
    second = case.imported(name, "b.txt", b"second", {"批次": "2"})

    assert first["id"] != second["id"]
    assert ids(workspace.search(name=name)["items"]) == [second["id"], first["id"]]
    assert workspace.detail(first["id"]) == first
    assert workspace.detail(second["id"]) == second

    renamed = patched(workspace, first["id"], {"name": case.name("renamed")})
    assert workspace.detail(first["id"]) == renamed
    assert workspace.detail(second["id"]) == second

    workspace.deleted(first["id"])
    assert workspace.get(first["id"]).status_code == 404
    assert workspace.detail(second["id"]) == second
    assert ids(workspace.search(name=name)["items"]) == [second["id"]]


def test_a_multi_megabyte_original_imports_reads_and_deletes(
    case: Case, workspace: Workspace
) -> None:
    body = bytes(range(256)) * (4 * _MEGABYTE // 256)

    imported = case.imported(case.name(), "big.txt", body)

    assert workspace.detail(imported["id"]) == imported
    workspace.deleted(imported["id"])
    assert workspace.get(imported["id"]).status_code == 404


def test_delete_is_gone_from_detail_search_list_and_count(
    case: Case, workspace: Workspace
) -> None:
    before = workspace.literature_count()
    imported = case.imported(case.name(), "a.txt", b"a", {"批次": case.name()})
    assert workspace.literature_count() == before + 1

    response = workspace.delete(imported["id"])

    assert response.status_code == 204
    assert response.content == b""
    assert workspace.get(imported["id"]).status_code == 404
    assert workspace.search(name=case.name())["items"] == []
    assert imported["id"] not in ids(workspace.search_all())
    assert workspace.literature_count() == before
    assert workspace.delete(imported["id"]).status_code == 404
