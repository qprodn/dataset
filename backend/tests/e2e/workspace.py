"""测试项目里的文献操作，以及测试文献的命名和清理。"""

import json
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from .client import Api

TEST_PROJECT_NAME = "测试项目"
NAME_PREFIX = "e2e-"

type Json = dict[str, Any]


def items_on_all_pages(
    api: Api, path: str, params: Sequence[tuple[str, str]] = ()
) -> list[Json]:
    """把一个分页列表接口从头翻到尾，返回所有页的 items。

    每页取接口允许的最大值 100 条，按响应里的 total 判断还有没有下一页。
    """
    items: list[Json] = []
    page = 1
    while True:
        query = [*params, ("page", str(page)), ("page_size", "100")]
        result = api.expect(api.get(path, params=query), 200).json()
        items.extend(result["items"])
        if page * result["page_size"] >= result["total"]:
            return items
        page += 1


def _search_params(
    *,
    name: str | None,
    metadata: Sequence[tuple[str, str]],
    has: Sequence[str],
) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = []
    if name is not None:
        params.append(("name", name))
    for key, value in metadata:
        params += [("metadata_key", key), ("metadata_value", value)]
    params += [("metadata_has", key) for key in has]
    return params


class Workspace:
    """测试项目：测试的所有文献操作都挂在它下面。"""

    def __init__(self, api: Api, project_id: str, run_id: str) -> None:
        self.api = api
        self.project_id = project_id
        self.run_id = run_id
        # 运行开始时（清掉上次的测试文献之后）项目里的篇数，篇数的断言按它算。
        self.baseline_count = 0

    def name(self, label: str) -> str:
        """测试文献的名称：e2e- 开头，后面是本次运行的标识和用例的说明。"""
        return f"{NAME_PREFIX}{self.run_id}-{label}"

    @property
    def literature_path(self) -> str:
        return f"/projects/{self.project_id}/literature"

    def one_path(self, literature_id: str) -> str:
        return f"{self.literature_path}/{literature_id}"

    def original_path(self, literature_id: str) -> str:
        return f"{self.one_path(literature_id)}/original"

    def chunks_path(self, literature_id: str) -> str:
        return f"{self.one_path(literature_id)}/chunks"

    def chunk_path(self, literature_id: str, chunk_id: str) -> str:
        return f"{self.chunks_path(literature_id)}/{chunk_id}"

    def import_literature(
        self,
        name: str,
        filename: str,
        body: bytes,
        metadata: Mapping[str, str] | str | None = None,
    ) -> httpx.Response:
        """导入一篇文献，返回原始响应。metadata 是字符串时原样发出，None 就不带这个字段。"""
        data = {"name": name}
        if isinstance(metadata, str):
            data["metadata"] = metadata
        elif metadata is not None:
            data["metadata"] = json.dumps(metadata, ensure_ascii=False)
        return self.api.post(
            self.literature_path,
            data=data,
            files={"original": (filename, body, "application/octet-stream")},
            size_bytes=len(body),
        )

    def get(self, literature_id: str) -> httpx.Response:
        return self.api.get(self.one_path(literature_id))

    def detail(self, literature_id: str) -> Json:
        """取详情，要求返回 200。"""
        return self.api.expect(self.get(literature_id), 200).json()

    def search(
        self,
        *,
        name: str | None = None,
        metadata: Sequence[tuple[str, str]] = (),
        has: Sequence[str] = (),
        page: int | None = None,
        page_size: int | None = None,
    ) -> Json:
        """文献检索，要求返回 200，给出分页响应（items/total/page/page_size）。

        metadata 是一对对（键，值），has 是要有的键；page/page_size 不传就走接口默认值。
        """
        params = _search_params(name=name, metadata=metadata, has=has)
        if page is not None:
            params.append(("page", str(page)))
        if page_size is not None:
            params.append(("page_size", str(page_size)))
        return self.api.expect(self.api.get(self.literature_path, params=params), 200).json()

    def search_all(
        self,
        *,
        name: str | None = None,
        metadata: Sequence[tuple[str, str]] = (),
        has: Sequence[str] = (),
    ) -> list[Json]:
        """文献检索的所有命中项：按页取完，不受每页条数限制。"""
        params = _search_params(name=name, metadata=metadata, has=has)
        return items_on_all_pages(self.api, self.literature_path, params)

    def patch(self, literature_id: str, changes: Mapping[str, object]) -> httpx.Response:
        return self.api.patch(self.one_path(literature_id), json=changes)

    def delete(self, literature_id: str) -> httpx.Response:
        return self.api.delete(self.one_path(literature_id))

    def deleted(self, literature_id: str) -> None:
        """删除，要求返回 204。"""
        self.api.expect(self.delete(literature_id), 204)

    def literature_count(self) -> int:
        project = self.api.expect(self.api.get(f"/projects/{self.project_id}"), 200).json()
        return project["literature_count"]

    def sweep_leftovers(self) -> int:
        """把测试项目里名称以 e2e- 开头的文献全部删掉，返回删了几篇。"""
        found = self.search_all(name=NAME_PREFIX)
        leftovers = [item for item in found if item["name"].startswith(NAME_PREFIX)]
        for item in leftovers:
            self.deleted(item["id"])
        return len(leftovers)


class Case:
    """一个用例：它建的文献都记在这里，用例成功就删掉，失败就留着现场。"""

    def __init__(self, space: Workspace, label: str) -> None:
        self.space = space
        self.label = label
        self._created: list[str] = []

    def name(self, suffix: str = "") -> str:
        """这个用例建的文献的名称，带本次运行的标识；同一个用例建几篇时用 suffix 区分。"""
        return self.space.name(f"{self.label}-{suffix}" if suffix else self.label)

    def import_literature(
        self,
        name: str,
        filename: str,
        body: bytes,
        metadata: Mapping[str, str] | str | None = None,
    ) -> httpx.Response:
        """导入一篇文献，返回原始响应；导入成功的记下来，用例成功后清理。"""
        response = self.space.import_literature(name, filename, body, metadata)
        if response.status_code == 201:
            self._created.append(response.json()["id"])
        return response

    def imported(
        self,
        name: str,
        filename: str,
        body: bytes,
        metadata: Mapping[str, str] | str | None = None,
    ) -> Json:
        """导入一篇文献，要求返回 201，给出响应里的文献。"""
        response = self.import_literature(name, filename, body, metadata)
        return self.space.api.expect(response, 201).json()

    def clean_up(self) -> None:
        """删掉这个用例建的、还在的文献；用例自己已经删掉的（404）不算错。"""
        for literature_id in self._created:
            response = self.space.delete(literature_id)
            if response.status_code != 404:
                self.space.api.expect(response, 204)
