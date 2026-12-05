"""收尾：桶里的对象集合和原件记录的存储键集合完全相等。

文件名以 99 开头，排在别的用例之后。失败的用例留下的文献也算在内：
它们的记录和对象都还在，两边仍然相等。
"""

from .storage import Storage

_SHOWN = 50


def _listed(keys: list[str]) -> str:
    shown = ", ".join(keys[:_SHOWN])
    more = f" …（共 {len(keys)} 个）" if len(keys) > _SHOWN else ""
    return shown + more


def test_the_bucket_holds_exactly_the_recorded_objects(storage: Storage) -> None:
    recorded = storage.recorded_keys()
    in_bucket = storage.bucket_keys()

    orphans = sorted(in_bucket - recorded)
    dangling = sorted(recorded - in_bucket)

    problems: list[str] = []
    if orphans:
        problems.append(f"桶里有 {len(orphans)} 个孤儿对象（没有原件记录）：{_listed(orphans)}")
    if dangling:
        problems.append(
            f"有 {len(dangling)} 条原件记录指向桶里不存在的对象：{_listed(dangling)}"
        )
    assert not problems, "\n".join(problems)
