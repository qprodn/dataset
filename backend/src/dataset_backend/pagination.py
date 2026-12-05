from dataclasses import dataclass
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, Field

Item = TypeVar("Item")

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class InvalidPagination(Exception):
    """分页参数越界。`str()` 就是接口契约里的 `detail` 原文。"""


@dataclass(frozen=True)
class PageParams:
    """一次列表请求要哪一页、一页几条。"""

    page: int
    page_size: int

    @property
    def limit(self) -> int:
        return self.page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(page: int | None, page_size: int | None) -> PageParams:
    """把接口收到的分页参数落成 PageParams，越界抛 InvalidPagination。

    不带参数就是默认的第一页 20 条。
    """
    resolved_page = 1 if page is None else page
    resolved_size = DEFAULT_PAGE_SIZE if page_size is None else page_size
    if resolved_page < 1:
        raise InvalidPagination("page must be at least 1")
    if resolved_size < 1 or resolved_size > MAX_PAGE_SIZE:
        raise InvalidPagination("page_size must be between 1 and 100")
    return PageParams(page=resolved_page, page_size=resolved_size)


@dataclass(frozen=True)
class PageResult(Generic[Item]):
    """一页的内容和这次查询命中的总条数。"""

    items: list[Item]
    total: int


class PagedResponse(BaseModel, Generic[Item]):
    """列表接口的分页响应，各列表接口共用这个形状。"""

    items: Annotated[
        list[Item],
        Field(description="本页的内容，按 id 倒序，新的在前。"),
    ]
    total: Annotated[
        int,
        Field(description="这次查询命中的总条数，不分页。", examples=[25]),
    ]
    page: Annotated[int, Field(description="页码，从 1 开始。", examples=[1])]
    page_size: Annotated[
        int, Field(description="这一页最多几条。", examples=[20])
    ]
