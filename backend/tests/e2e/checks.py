"""几个用例都要用的小断言和转换。"""

from collections.abc import Mapping, Sequence
from datetime import datetime

from .workspace import Json, Workspace


def when(value: object) -> datetime:
    """响应里的时间转成带时区的 datetime。不能拿字符串直接比大小：没有微秒时 isoformat 不带小数部分。"""
    assert isinstance(value, str), value
    moment = datetime.fromisoformat(value)
    assert moment.utcoffset() is not None, f"时间没带时区：{value}"
    return moment


def ids(items: Sequence[Json]) -> list[str]:
    return [item["id"] for item in items]


def patched(space: Workspace, literature_id: str, changes: Mapping[str, object]) -> Json:
    """改文献，要求返回 200，给出改后的文献。"""
    return space.api.expect(space.patch(literature_id, changes), 200).json()
