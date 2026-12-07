from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.chunk.application import ChunkService
from dataset_backend.chunk.domain import (
    Chunk,
    ChunkNotFound,
    ChunkQuery,
    EmptyChunks,
    InvalidContent,
    NewChunk,
    ProjectChunk,
)
from dataset_backend.errors import (
    INVALID_ID,
    INVALID_PAGINATION,
    NOT_FOUND,
    PROJECT_NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.literature.domain import (
    InvalidMetadata,
    LiteratureHasQuestions,
    LiteratureNotFound,
)
from dataset_backend.literature.http import LiteratureId, ProjectId
from dataset_backend.pagination import (
    InvalidPagination,
    PagedResponse,
    page_params,
)
from dataset_backend.project.domain import ProjectNotFound

ChunkId = Annotated[UUID, Path(description="文本块编号。")]


class ChunkItem(BaseModel):
    """上传请求里的一块文本块。"""

    model_config = ConfigDict(extra="forbid")

    content: Annotated[
        str,
        Field(
            description="这一块的正文。空字符串或只有空白返回 422。",
            examples=["给水泵启动前应检查进口压力。"],
        ),
    ]
    metadata: Annotated[
        object,
        Field(
            description="这一块的文本块 metadata，要传键和值都是字符串的对象。不填按 {} 处理。",
            examples=[{"段落": "前言"}, {}],
        ),
    ] = {}


class ChunksBody(BaseModel):
    """整批上传文本块的请求体：一篇文献的全部文本块。"""

    model_config = ConfigDict(extra="forbid")

    chunks: Annotated[
        list[ChunkItem],
        Field(
            description="这篇文献的全部文本块，整批一次替换。至少要有一块，空数组返回 422。",
            examples=[[{"content": "第一块。"}, {"content": "第二块。", "metadata": {"段落": "正文"}}]],
        ),
    ]


UploadBody = Annotated[
    ChunksBody,
    Body(
        openapi_examples={
            "两块，一块带 metadata": {
                "value": {
                    "chunks": [
                        {"content": "给水泵启动前应检查进口压力。", "metadata": {"段落": "前言"}},
                        {"content": "启动后运行 10 分钟无异音。"},
                    ]
                }
            },
            "只有一块": {"value": {"chunks": [{"content": "规程全文。"}]}},
        }
    ),
]


class ChunkResponse(BaseModel):
    """接口返回的一块文本块。"""

    id: Annotated[
        UUID,
        Field(
            description="文本块编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d51"],
        ),
    ]
    project_id: Annotated[
        UUID,
        Field(
            description="所属项目的编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4c"],
        ),
    ]
    literature_id: Annotated[
        UUID,
        Field(
            description="来源文献的编号。文献删除并选择保留文本块之后，这个编号不再能用来访问。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4e"],
        ),
    ]
    source_name: Annotated[
        str,
        Field(
            description="上传时来源文献的名称。文献之后改名或删除，这个值不变。",
            examples=["给水泵运行规程"],
        ),
    ]
    content: Annotated[
        str,
        Field(description="这一块的正文。", examples=["给水泵启动前应检查进口压力。"]),
    ]
    metadata: Annotated[
        dict[str, str],
        Field(
            description="文本块 metadata，键和值都是字符串。没有就是空对象。",
            examples=[{"段落": "前言"}],
        ),
    ]
    created_at: Annotated[
        str,
        Field(
            description="上传时间。UTC，ISO 8601，形如 2026-12-05T08:00:00.123456+00:00。",
            examples=["2026-12-05T08:00:00.123456+00:00"],
        ),
    ]


class ProjectChunkResponse(ChunkResponse):
    """项目级块列表里的一块：原有字段再加问题数和当前文献名称。"""

    question_count: Annotated[
        int,
        Field(description="这块文本块现在有几条问题。", examples=[3]),
    ]
    literature_name: Annotated[
        str | None,
        Field(
            description="这块当前所属文献的名称。文献已删除并保留文本块时是 null。",
            examples=["给水泵运行规程"],
        ),
    ]


class ProjectChunkListResponse(PagedResponse[ProjectChunkResponse]):
    """项目级块列表的分页响应。"""


_UPLOAD_INVALID: Responses = {
    422: {
        "description": (
            "请求体没通过校验（`chunks` 不是数组、块里缺了 `content`、块里或请求体里带了别的键、"
            "`content` 不是字符串，`detail` 是数组），或者违反了规则（`detail` 是一句话）："
            "`chunks` 是空数组、某块的正文是空白的、某块的文本块 metadata 不是字符串键值对，"
            "或者这篇文献旧的一组块里有一块带着问题（整组覆盖会把问题带走）。"
            "检查的顺序见接口说明。"
        ),
        "model": ErrorResponse,
        "content": examples(
            {
                "请求体没通过校验": {
                    "detail": [
                        {
                            "type": "missing",
                            "loc": ["body", "chunks", 0, "content"],
                            "msg": "Field required",
                            "input": None,
                        }
                    ]
                },
                "违反规则": {"detail": "chunks must not be empty"},
                "旧块上有问题": {
                    "detail": "literature has chunks with questions; delete the questions first"
                },
            }
        ),
    }
}

_CHUNK_NOT_FOUND: Responses = {
    404: {
        "description": (
            "项目不存在，这篇文献不存在或属于别的项目，或者这块文本块不属于这篇文献。"
            "`detail` 是 `project`/`literature`/`chunk` <编号> was not found。"
        ),
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "文献不存在或属于别的项目": {
                    "detail": "literature 00000000-0000-7000-8000-000000000002 was not found"
                },
                "文本块不存在或不属于这篇文献": {
                    "detail": "chunk 00000000-0000-7000-8000-000000000003 was not found"
                },
            }
        ),
    }
}


def chunk_router(service: ChunkService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.post(
        "/{project_id}/literature/{literature_id}/chunks",
        status_code=201,
        summary="上传一篇文献的全部文本块",
        response_description="创建的全部文本块，按 id 排序。",
        responses=NOT_FOUND | _UPLOAD_INVALID,
    )
    def upload_chunks(
        project_id: ProjectId, literature_id: LiteratureId, body: UploadBody
    ) -> list[ChunkResponse]:
        """把一篇原始文献的全部文本块整批上传给这篇文献，一个请求就是一组，存进去之前先把旧的一组整组换掉。

        文本块由外部程序切好（见词汇表「切分」），服务端不切分、不合并：请求里给几块，这篇文献就正好是这几块。
        同一篇文献重传，旧的块和它们的文本块 metadata 全部删掉，换成这一批。

        请求体是 JSON，`chunks` 是块的数组，每块有 `content` 和可选的 `metadata`。
        请求体没通过校验（`chunks` 不是数组、块里缺了 `content`、块里或请求体里带了别的键、`content` 不是字符串），
        直接返回 422，`detail` 是数组。字段过了校验之后，按下面的顺序检查，前一条不过就不再往后查：

        | 顺序 | 情况 | 返回 | `detail` |
        | --- | --- | --- | --- |
        | 1 | 项目不存在 | 404 | `project <编号> was not found` |
        | 2 | 文献不存在，或者属于别的项目 | 404 | `literature <编号> was not found` |
        | 3 | `chunks` 是空数组 | 422 | `chunks must not be empty` |
        | 4 | 某块的 `content` 是空字符串或只有空白 | 422 | `content is required` |
        | 5 | 某块的 `metadata` 不是键和值都是字符串的对象 | 422 | `metadata must be an object of strings` |
        | 6 | 旧的一组块里有一块带着问题 | 422 | `literature has chunks with questions; delete the questions first` |

        第 4、5 条按数组顺序逐块检查，第一个不合规则的块先报；同一块先查 `content` 再查 `metadata`。

        第 6 条是重传保护：只要旧的一组块里有一块带着问题，整组覆盖就整体失败，
        旧批次、旧块的文本块 metadata 和问题都原样保留，要先删掉那些问题再重传。
        这项检查在文献行锁内、和整组覆盖同一个事务，两个上传同时打同一篇文献也绕不过去。

        几条规则：

        - 上传时把文献当时的名称记到每块的 `source_name` 上，之后文献改名或删除，这个值不变。
        - 重传是幂等的整组覆盖：成功之后这篇文献恰好是这一批块，块的编号每次重新生成。
        - 每块的 `metadata` 不填按 `{}` 处理。
        - 经线上入口（Caddy）时请求体上限 200MB，超出返回 413。

        返回 201 和创建的全部文本块，按 `id` 排序，结构和「取一块文本块」一样。
        """
        try:
            chunks = service.upload(
                project_id,
                literature_id,
                [
                    NewChunk(content=item.content, metadata=item.metadata)
                    for item in body.chunks
                ],
            )
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (
            EmptyChunks,
            InvalidContent,
            InvalidMetadata,
            LiteratureHasQuestions,
        ) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return [_json(chunk) for chunk in chunks]

    @router.get(
        "/{project_id}/literature/{literature_id}/chunks",
        summary="列出一篇文献的全部文本块",
        response_description="这篇文献的全部文本块，按 id 排序；没有块就是空数组。",
        responses=NOT_FOUND | INVALID_ID,
    )
    def list_chunks(
        project_id: ProjectId, literature_id: LiteratureId
    ) -> list[ChunkResponse]:
        """列出上传到这篇文献的全部文本块，按 id 排序。

        id 是 UUIDv7，批与批之间就是上传的先后；同一批内部的先后不做保证，调用方不能依赖。
        不分页，一次给全。项目不存在、文献不存在或属于别的项目返回 404；这篇文献没传过块就是空数组。
        """
        try:
            chunks = service.list(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [_json(chunk) for chunk in chunks]

    @router.get(
        "/{project_id}/literature/{literature_id}/chunks/{chunk_id}",
        summary="取一块文本块",
        response_description="这块文本块。",
        responses=_CHUNK_NOT_FOUND | INVALID_ID,
    )
    def get_chunk(
        project_id: ProjectId, literature_id: LiteratureId, chunk_id: ChunkId
    ) -> ChunkResponse:
        """取一块文本块的正文和文本块 metadata。

        项目、文献、块任一不存在，或者这块不属于路径里这篇文献、这个项目，都返回 404。
        """
        try:
            chunk = service.get(project_id, literature_id, chunk_id)
        except (ProjectNotFound, LiteratureNotFound, ChunkNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(chunk)

    @router.get(
        "/{project_id}/chunks",
        summary="列出项目里的文本块",
        response_description="这一页的文本块，按文献编号和块编号升序；带问题数和当前文献名称。",
        responses=PROJECT_NOT_FOUND | INVALID_PAGINATION | INVALID_ID,
    )
    def list_project_chunks(
        project_id: ProjectId,
        literature_id: Annotated[
            UUID | None,
            Query(description="只看这篇文献的文本块。别的项目的编号按空结果处理。"),
        ] = None,
        has_questions: Annotated[
            bool | None,
            Query(
                description="true 只看已经出过题的块；false 只看还没有问题的块；不带就不筛。"
            ),
        ] = None,
        page: Annotated[
            int | None, Query(description="页码，从 1 开始。不带就是第 1 页。")
        ] = None,
        page_size: Annotated[
            int | None, Query(description="每页几条。不带就是 20，最大 100。")
        ] = None,
    ) -> ProjectChunkListResponse:
        """列出这个项目里的全部文本块，跨文献。

        这是全站「列表按 id 倒序」的两个例外之一：先按 `literature_id` 升序
        （空值在后），同一篇文献里再按块编号升序。问题列表也按 id 升序。

        每块带原有字段，再加 `question_count`（这块现在有几条问题）和
        `literature_name`（当前文献名称；文献已删除并保留文本块时是 null，
        `source_name` 仍是上传时的名称）。

        筛选：

        - `literature_id`：只看这篇文献的块。
        - `has_questions`：`false` 只看还没有问题的块，`true` 只看已经出过题的块。

        分页按全站约定；`total` 是筛选后的总块数。项目不存在返回 404。
        """
        try:
            params = page_params(page, page_size)
            result = service.list_project(
                project_id,
                ChunkQuery(literature_id=literature_id, has_questions=has_questions),
                params,
            )
        except InvalidPagination as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return ProjectChunkListResponse(
            items=[_project_json(item) for item in result.items],
            total=result.total,
            page=params.page,
            page_size=params.page_size,
        )

    return router


def _project_json(item: ProjectChunk) -> ProjectChunkResponse:
    return ProjectChunkResponse(
        id=item.chunk.id,
        project_id=item.chunk.project_id,
        literature_id=item.chunk.literature_id,
        source_name=item.chunk.source_name,
        content=item.chunk.content,
        metadata=item.chunk.metadata,
        created_at=item.chunk.created_at.isoformat(),
        question_count=item.question_count,
        literature_name=item.literature_name,
    )


def _json(chunk: Chunk) -> ChunkResponse:
    return ChunkResponse(
        id=chunk.id,
        project_id=chunk.project_id,
        literature_id=chunk.literature_id,
        source_name=chunk.source_name,
        content=chunk.content,
        metadata=chunk.metadata,
        created_at=chunk.created_at.isoformat(),
    )
