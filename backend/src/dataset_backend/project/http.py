from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.errors import (
    INVALID_ID,
    INVALID_PAGINATION,
    PROJECT_NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.names import InvalidName
from dataset_backend.pagination import (
    InvalidPagination,
    PagedResponse,
    page_params,
)
from dataset_backend.project.application import ProjectService
from dataset_backend.project.domain import Project, ProjectNotFound


class ProjectCreate(BaseModel):
    """新建项目的请求体。"""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        Field(
            description="项目名称。必填，去掉首尾空白后不能是空的，可以和已有的项目重名。",
            examples=["电厂规程问答"],
        ),
    ]


CreateBody = Annotated[
    ProjectCreate,
    Body(openapi_examples={"新建一个项目": {"value": {"name": "电厂规程问答"}}}),
]


class ProjectResponse(BaseModel):
    """接口返回的一个项目。"""

    id: Annotated[
        UUID,
        Field(
            description="项目编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4e"],
        ),
    ]
    name: Annotated[str, Field(description="项目名称。", examples=["电厂规程问答"])]
    created_at: Annotated[
        str,
        Field(
            description="创建时间。UTC，ISO 8601，形如 2026-12-04T08:00:00.123456+00:00。",
            examples=["2026-12-04T08:00:00.123456+00:00"],
        ),
    ]
    literature_count: Annotated[
        int, Field(description="项目里原始文献的篇数。", examples=[3])
    ]


class ProjectListResponse(PagedResponse[ProjectResponse]):
    """项目列表的分页响应。"""


_CREATE_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（缺了 `name`、`name` 不是字符串、带了别的键，`detail` 是数组），或者名称去掉首尾空白后是空的（`detail` 是 `name is required`）。",
        "model": ErrorResponse,
        "content": examples(
            {
                "请求体没通过校验": {
                    "detail": [
                        {
                            "type": "string_type",
                            "loc": ["body", "name"],
                            "msg": "Input should be a valid string",
                            "input": 1,
                        }
                    ]
                },
                "名称是空的": {"detail": "name is required"},
            }
        ),
    }
}


def project_router(service: ProjectService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.post(
        "",
        status_code=201,
        summary="新建项目",
        response_description="新建的项目。",
        responses=_CREATE_INVALID,
    )
    def create(project: CreateBody) -> ProjectResponse:
        """新建一个项目，只填名称。

        名称必填，去掉首尾空白后不能是空的，可以和已有的项目重名。
        请求体里缺了 `name`、`name` 不是字符串，或者带了别的键，返回 422（请求校验没过）。

        返回 201 和新建的项目，`literature_count` 是 0。
        项目现在没有改名和删除的接口。
        """
        try:
            created = service.create(project.name)
        except InvalidName as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(created)

    @router.get(
        "",
        summary="列出项目",
        response_description="这一页的项目，按 id 倒序，新的在前。",
        responses=INVALID_PAGINATION,
    )
    def list_projects(
        page: Annotated[
            int | None, Query(description="页码，从 1 开始。不带就是第 1 页。")
        ] = None,
        page_size: Annotated[
            int | None, Query(description="每页几条。不带就是 20，最大 100。")
        ] = None,
    ) -> ProjectListResponse:
        """列出项目，按 id 倒序，新的在前（id 是 uuid7，前缀带毫秒时间戳）。

        不带分页参数给第一页 20 条。`total` 是项目的总条数。每个项目带
        `literature_count`。还没有项目时 `items` 是空数组、`total` 是 0。
        `page` 超出总页数不报错，`items` 是空数组；`page` 小于 1 或 `page_size`
        超出 1 到 100 返回 422，`detail` 是 `page must be at least 1` 或
        `page_size must be between 1 and 100`。
        """
        try:
            params = page_params(page, page_size)
        except InvalidPagination as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        result = service.list(params)
        return ProjectListResponse(
            items=[_json(project) for project in result.items],
            total=result.total,
            page=params.page,
            page_size=params.page_size,
        )

    @router.get(
        "/{project_id}",
        summary="取一个项目",
        response_description="这个项目。",
        responses=PROJECT_NOT_FOUND | INVALID_ID,
    )
    def get_project(
        project_id: Annotated[UUID, Path(description="项目编号。")],
    ) -> ProjectResponse:
        """取一个项目。

        编号不是 UUID 返回 422；项目不存在返回 404。
        """
        try:
            project = service.get(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(project)

    return router


def _json(project: Project) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        created_at=project.created_at.isoformat(),
        literature_count=project.literature_count,
    )
