from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.chunk.application import ChunkService
from dataset_backend.chunk.domain import (
    Chunk,
    ChunkNotFound,
    EmptyChunks,
    InvalidContent,
    NewChunk,
)
from dataset_backend.errors import (
    INVALID_ID,
    NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.literature.domain import InvalidMetadata, LiteratureNotFound
from dataset_backend.literature.http import LiteratureId, ProjectId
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


_UPLOAD_INVALID: Responses = {
    422: {
        "description": (
            "请求体没通过校验（`chunks` 不是数组、块里缺了 `content`、块里或请求体里带了别的键、"
            "`content` 不是字符串，`detail` 是数组），或者违反了规则（`detail` 是一句话）："
            "`chunks` 是空数组、某块的正文是空白的、某块的文本块 metadata 不是字符串键值对。"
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

        第 4、5 条按数组顺序逐块检查，第一个不合规则的块先报；同一块先查 `content` 再查 `metadata`。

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
        except (EmptyChunks, InvalidContent, InvalidMetadata) as error:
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

    return router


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
