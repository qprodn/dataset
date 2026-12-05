"""主流程·文献检索：名称子串（区分大小写）、metadata 精确匹配、有这个键，以及三者组合。

条件里都带用例的名称（含本次运行的标识），不受项目里别的文献影响。
"""

from .checks import ids
from .workspace import Case, Workspace


def test_search_by_name_is_a_case_sensitive_substring(case: Case, workspace: Workspace) -> None:
    first = case.imported(case.name("alpha-Pump"), "a.txt", b"a")
    second = case.imported(case.name("beta-pump"), "b.txt", b"b")

    assert ids(workspace.search(name=case.name())["items"]) == [second["id"], first["id"]]
    assert ids(workspace.search(name=case.name("alpha"))["items"]) == [first["id"]]
    assert ids(workspace.search(name=case.name("alpha-Pump"))["items"]) == [first["id"]]
    assert workspace.search(name=case.name("alpha-pump"))["items"] == []
    assert workspace.search(name=case.name("beta-Pump"))["items"] == []


def test_search_by_metadata_is_exact_and_needs_every_pair(
    case: Case, workspace: Workspace
) -> None:
    tag = case.name()
    one = case.imported(case.name("one"), "a.txt", b"a", {"批次": tag, "来源": "电厂"})
    two = case.imported(case.name("two"), "b.txt", b"b", {"批次": tag, "来源": "电网"})
    case.imported(case.name("three"), "c.txt", b"c", {"批次": f"{tag}-x", "来源": "电厂"})

    assert ids(workspace.search(metadata=[("批次", tag)])["items"]) == [two["id"], one["id"]]
    assert ids(workspace.search(metadata=[("批次", tag), ("来源", "电厂")])["items"]) == [
        one["id"]
    ]
    assert workspace.search(metadata=[("批次", tag[:-1])])["items"] == []
    assert workspace.search(metadata=[("批次", tag), ("来源", "不存在")])["items"] == []


def test_search_by_having_a_metadata_key(case: Case, workspace: Workspace) -> None:
    key = f"密级-{case.name()}"
    marked = case.imported(case.name("marked"), "a.txt", b"a", {key: "内部", "年份": "2021"})
    case.imported(case.name("plain"), "b.txt", b"b", {"年份": "2021"})

    assert ids(workspace.search(has=[key])["items"]) == [marked["id"]]
    assert workspace.search(has=[f"{key}-x"])["items"] == []


def test_search_combines_name_metadata_and_key(case: Case, workspace: Workspace) -> None:
    tag = case.name()
    key = f"密级-{tag}"
    match = case.imported(case.name("match"), "a.txt", b"a", {"批次": tag, key: "内部"})
    case.imported(case.name("other-batch"), "b.txt", b"b", {"批次": f"{tag}-x", key: "内部"})
    case.imported(case.name("no-key"), "c.txt", b"c", {"批次": tag})
    # 名称里不含 tag：另外两个条件都满足，只有名称条件把它挡在外面。
    case.imported(workspace.name(f"zz-{case.label}"), "d.txt", b"d", {"批次": tag, key: "内部"})

    found = workspace.search(name=tag, metadata=[("批次", tag)], has=[key])

    assert ids(found["items"]) == [match["id"]]
