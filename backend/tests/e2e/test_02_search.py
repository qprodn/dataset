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


def test_search_name_strips_surrounding_space_and_ignores_a_blank_condition(
    case: Case, workspace: Workspace
) -> None:
    tag = case.name()
    first = case.imported(case.name("alpha"), "a.txt", b"a", {"批次": tag})
    second = case.imported(case.name("beta"), "b.txt", b"b", {"批次": tag})

    spaced = workspace.search(
        name=f"  {case.name('alpha')}  ", metadata=[("批次", tag)]
    )
    blank = workspace.search(name="   ", metadata=[("批次", tag)])

    assert ids(spaced["items"]) == [first["id"]]
    assert ids(blank["items"]) == [second["id"], first["id"]]


def test_search_treats_percent_and_underscore_as_literals(
    case: Case, workspace: Workspace
) -> None:
    tag = case.name()
    # 公共前缀里不能有 _ 或 %，否则四篇都会命中字面检索，看不出区分。
    prefix = workspace.name("literal")
    percent = case.imported(f"{prefix}-100%-pump", "a.txt", b"a", {"批次": tag})
    case.imported(f"{prefix}-100x-pump", "b.txt", b"b", {"批次": tag})
    underscore = case.imported(f"{prefix}-a_b", "c.txt", b"c", {"批次": tag})
    case.imported(f"{prefix}-axb", "d.txt", b"d", {"批次": tag})

    found_percent = workspace.search(name="%", metadata=[("批次", tag)])
    found_underscore = workspace.search(name="_", metadata=[("批次", tag)])

    assert ids(found_percent["items"]) == [percent["id"]]
    assert ids(found_underscore["items"]) == [underscore["id"]]


def test_search_keeps_space_in_metadata_values(
    case: Case, workspace: Workspace
) -> None:
    tag = case.name()
    key = f"来源-{tag}"
    spaced = case.imported(case.name("spaced"), "a.txt", b"a", {key: " 电厂 "})
    plain = case.imported(case.name("plain"), "b.txt", b"b", {key: "电厂"})

    found_spaced = workspace.search(metadata=[(key, " 电厂 ")])
    found_plain = workspace.search(metadata=[(key, "电厂")])

    assert ids(found_spaced["items"]) == [spaced["id"]]
    assert ids(found_plain["items"]) == [plain["id"]]


def test_search_ignores_blank_metadata_conditions(
    case: Case, workspace: Workspace
) -> None:
    tag = case.name()
    imported = case.imported(case.name(), "a.txt", b"a", {"批次": tag})

    with_blank_has = workspace.search(metadata=[("批次", tag)], has=["   "])
    with_blank_pair = workspace.search(metadata=[("批次", tag), (" ", " ")])

    assert ids(with_blank_has["items"]) == [imported["id"]]
    assert ids(with_blank_pair["items"]) == [imported["id"]]


def test_search_with_no_match_has_total_zero(workspace: Workspace) -> None:
    result = workspace.search(name=f"没有这篇-{workspace.run_id}")

    assert result["items"] == []
    assert result["total"] == 0
