import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from dataset_backend.file.application import FileService
from dataset_backend.file.config import build_object_store
from dataset_backend.file.domain import ObjectStore
from dataset_backend.file.infrastructure import PostgresObjectRepository
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.http import literature_router
from dataset_backend.literature.infrastructure import PostgresLiteratureRepository
from dataset_backend.project.application import ProjectService
from dataset_backend.project.http import project_router
from dataset_backend.project.infrastructure import PostgresProjectRepository
from dataset_backend.schema import apply_schema


DESCRIPTION = """数据集制作的后端接口。现在只有项目和项目里的原始文献两部分；切分、问题、答案和各种导出还没有做成接口。

**约定**

- 接口入口：线上是 `/dataset/api`，本页的 Try it out 会自动带上（见 Servers）。没有鉴权。
- 编号都是 UUID，放在路径里。
- 时间都是 UTC，ISO 8601 格式，形如 `2026-12-04T08:00:00.123456+00:00`。
- 列表接口分页：请求带 `page`（页码，从 1 开始，默认 1）和 `page_size`（每页几条，默认 20，最大 100）；响应是 `{"items": 本页内容, "total": 命中的总条数, "page": 当前页码, "page_size": 本页条数}`。排序一律按 id 倒序：id 是 uuid7，前缀带毫秒时间戳，等于新的在前（同一毫秒里的几条相对顺序不定；id 全序，翻页不重不漏）。`page` 超出总页数不报错，`items` 是空数组、`total` 照常；`page` 小于 1 或 `page_size` 超出 1 到 100 返回 422。
- 出错时响应体是 `{"detail": ...}`。`detail` 的原文是英文，各接口的说明里列了每种情况和对应的原文：
  - **404**：编号不存在。别的项目里的文献编号也当作不存在。
  - **422**：请求校验没过（`detail` 是数组），或者违反了规则（`detail` 是一句话），比如名称是空的、文献 metadata 不是字符串键值对、原件的类型不接受、检索条件不合规、分页参数越界。

**名称和 metadata 的规则**

- **名称**（项目和原始文献共用）：必填，去掉首尾空白后不能是空的，可以重名。
- **metadata**：键和值都是字符串的对象；同一个东西上一个键只有一个值。

**常见的调用顺序**

1. `POST /projects` 新建项目
2. `POST /projects/{project_id}/literature` 往项目里导入原始文献
3. `GET /projects/{project_id}/literature` 检索
4. `GET /projects/{project_id}/literature/{literature_id}/original` 取原件
5. `PATCH /projects/{project_id}/literature/{literature_id}` 改名称或文献 metadata
6. `DELETE /projects/{project_id}/literature/{literature_id}` 删除
"""

TAGS = [
    {
        "name": "项目",
        "description": "项目是一次制作，原始文献都在项目里。现在能新建项目、列出项目、取单个项目；项目不改名，也不删除。",
    },
    {
        "name": "原始文献",
        "description": "原始文献只属于一个项目，导入、检索、取原件、改名称和文献 metadata、删除都在项目内做。别的项目里的文献编号一律当作不存在。",
    },
    {"name": "健康检查", "description": "探活。"},
]


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    apply_schema(app.state.database_url)
    yield


def create_app(database_url: str, object_store: ObjectStore) -> FastAPI:
    files = FileService(PostgresObjectRepository(database_url), object_store)
    project = ProjectService(PostgresProjectRepository(database_url))
    literature = LiteratureService(PostgresLiteratureRepository(database_url), files, project)
    app = FastAPI(
        title="数据集制作 API",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=_lifespan,
    )
    app.state.database_url = database_url
    app.include_router(literature_router(literature), tags=["原始文献"])
    app.include_router(project_router(project), tags=["项目"])

    @app.get(
        "/health",
        summary="健康检查",
        response_description="服务在运行。",
        tags=["健康检查"],
    )
    def health() -> dict[str, str]:
        """服务在运行就返回 `{"status": "ok"}`。不检查数据库和对象存储。"""
        return {"status": "ok"}

    return app


def _database_url() -> str:
    return os.environ.get("DATABASE_URL", "postgresql://localhost/dataset")


app = create_app(_database_url(), build_object_store(os.environ))


def main() -> None:
    uvicorn.run("dataset_backend.main:app", host="127.0.0.1", port=8000)
