from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.chunk.domain import ChunkNotFound
from dataset_backend.errors import (
    INVALID_ID,
    INVALID_PAGINATION,
    PROJECT_NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.ga.domain import ModelNotSelected
from dataset_backend.literature.http import ProjectId
from dataset_backend.pagination import (
    InvalidPagination,
    PagedResponse,
    page_params,
)
from dataset_backend.project.domain import ProjectNotFound
from dataset_backend.question.application import QuestionService
from dataset_backend.question.domain import (
    GaPairSummary,
    GeneratedPairStatus,
    InvalidQuestionCount,
    InvalidQuestionText,
    QuestionGeneration,
    QuestionGenerationFailed,
    QuestionNotFound,
    QuestionQuery,
    QuestionView,
)

QuestionId = Annotated[UUID, Path(description="问题编号。")]
ChunkId = Annotated[UUID, Path(description="文本块编号。")]

QUESTION_NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在，或者这条问题不存在、属于别的项目。`detail` 是 `project <编号> was not found` 或 `question <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "问题不存在或属于别的项目": {
                    "detail": "question 00000000-0000-7000-8000-000000000002 was not found"
                },
            }
        ),
    }
}


class GaPairResponse(BaseModel):
    """问题所属的 GA 对（只给识别用的两个标题）。"""

    id: Annotated[
        UUID,
        Field(
            description="GA 对编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d60"],
        ),
    ]
    genre_title: Annotated[
        str, Field(description="体裁标题。", examples=["培训材料"])
    ]
    audience_title: Annotated[
        str, Field(description="受众标题。", examples=["新员工"])
    ]


class QuestionResponse(BaseModel):
    """接口返回的一条问题。"""

    id: Annotated[
        UUID,
        Field(
            description="问题编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d61"],
        ),
    ]
    project_id: Annotated[
        UUID,
        Field(
            description="所属项目的编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4c"],
        ),
    ]
    chunk_id: Annotated[
        UUID,
        Field(
            description="问题挂着的文本块编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d51"],
        ),
    ]
    text: Annotated[
        str,
        Field(
            description="问题正文。手写的和生成的都是去掉首尾空白后的文本。",
            examples=["给水泵启动前要检查什么？"],
        ),
    ]
    ga_pair: Annotated[
        GaPairResponse | None,
        Field(
            description="生成这条问题的 GA 对。手写的问题和 GA 对已删除的问题是 null。",
        ),
    ]
    source_name: Annotated[
        str,
        Field(
            description="所在文本块上传时的来源文献名称。文献改名或删除，这个值不变。",
            examples=["给水泵运行规程"],
        ),
    ]
    literature_name: Annotated[
        str | None,
        Field(
            description="所在文本块当前所属文献的名称。文献已删除并保留文本块时是 null。",
            examples=["给水泵运行规程"],
        ),
    ]
    created_at: Annotated[
        str,
        Field(
            description="创建时间。UTC，ISO 8601，形如 2026-12-05T08:00:00.123456+00:00。",
            examples=["2026-12-05T08:00:00.123456+00:00"],
        ),
    ]


class QuestionListResponse(PagedResponse[QuestionResponse]):
    """问题列表的分页响应。"""


class QuestionGenerateRequest(BaseModel):
    """给一块文本块生成问题的请求体。"""

    model_config = ConfigDict(extra="forbid")

    count: Annotated[
        object | None,
        Field(
            description="每套要生成几个问题，整数 1 到 50。不带时按块的正文长度算：max(1, ceil(字数 / 240))，再夹在 1 到 50。",
            examples=[3],
        ),
    ] = None


GenerateBody = Annotated[
    QuestionGenerateRequest,
    Body(
        openapi_examples={
            "按字数自动算": {"value": {}},
            "指定三题": {"value": {"count": 3}},
        }
    ),
]


class GeneratedPairResponse(BaseModel):
    """一次生成里某一对 GA 的结果；没有启用对时 `pairs` 是空数组。"""

    ga_pair_id: Annotated[
        UUID | None,
        Field(
            description="这一批问题归属的 GA 对。没有启用对时不会出现这种状态。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d60"],
        ),
    ]
    ok: Annotated[
        bool, Field(description="这一对是否成功。", examples=[True])
    ]
    error: Annotated[
        str | None,
        Field(
            description="这一对失败的原因；成功时是 null。",
            examples=["upstream model request timed out"],
        ),
    ]


class QuestionGenerationResponse(BaseModel):
    """一次单块问题生成的结果。"""

    questions: Annotated[
        list[QuestionResponse],
        Field(description="这次实际创建的问题，按生成顺序排列。"),
    ]
    pairs: Annotated[
        list[GeneratedPairResponse],
        Field(
            description="每一对 GA 的结果，按 pair_number 升序；没有启用对时是空数组。"
        ),
    ]
    requested_count: Annotated[
        int,
        Field(
            description="这次一共向模型要了多少题：count 乘以调用次数（启用对数，没有对时是 1）。",
            examples=[6],
        ),
    ]
    created_count: Annotated[
        int, Field(description="这次实际落库的问题条数。", examples=[5])
    ]


class QuestionCreate(BaseModel):
    """手写新增一条问题的请求体。"""

    model_config = ConfigDict(extra="forbid")

    chunk_id: Annotated[
        UUID,
        Field(
            description="问题挂在哪一块文本块上。块必须属于路径里的项目。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d51"],
        ),
    ]
    text: Annotated[
        str,
        Field(
            description="问题正文。去掉首尾空白后不能是空的；不会自动去重。",
            examples=["给水泵启动前要检查什么？"],
        ),
    ]


CreateBody = Annotated[
    QuestionCreate,
    Body(
        openapi_examples={
            "手写一个问题": {
                "value": {
                    "chunk_id": "019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d51",
                    "text": "给水泵启动前要检查什么？",
                }
            }
        }
    ),
]


class QuestionPatch(BaseModel):
    """改一条问题的请求体。只能改文本。"""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[
        str,
        Field(
            description="新的问题正文。去掉首尾空白后不能是空的；GA 归属不变。",
            examples=["给水泵启动前要检查哪些项目？"],
        ),
    ]


PatchBody = Annotated[
    QuestionPatch,
    Body(openapi_examples={"改问题文本": {"value": {"text": "给水泵启动前要检查哪些项目？"}}}),
]

_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（缺了字段、带了别的键、字段类型不对，`detail` 是数组），或者违反了规则（`detail` 是一句话）：问题文本去掉首尾空白后是空的。",
        "model": ErrorResponse,
        "content": examples({"文本是空的": {"detail": "text is required"}}),
    }
}

_CREATE_NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在，或者这块文本块不存在、属于别的项目。`detail` 是 `project <编号> was not found` 或 `chunk <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "文本块不存在或属于别的项目": {
                    "detail": "chunk 00000000-0000-7000-8000-000000000002 was not found"
                },
            }
        ),
    }
}


_GENERATE_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（`count` 不是整数或带了别的键，`detail` 是数组），或者违反了规则（`detail` 是一句话）：项目没有选中模型、`count` 不在 1 到 50。检查顺序见接口说明。",
        "model": ErrorResponse,
        "content": examples(
            {
                "没有选中模型": {"detail": "no model is selected"},
                "题数越界": {
                    "detail": "count must be an integer between 1 and 50"
                },
            }
        ),
    }
}

_GENERATE_UPSTREAM: Responses = {
    502: {
        "description": "所有对都失败：上游模型调用失败，或者返回的内容解析不出字符串数组。`detail` 不带请求体和密钥。",
        "model": ErrorResponse,
        "content": examples(
            {
                "上游失败": {"detail": "upstream model failed (status 500)"},
                "解析不出": {"detail": "model output is not a JSON string array"},
            }
        ),
    }
}

_GENERATE_TIMEOUT: Responses = {
    504: {
        "description": "所有对都因为上游模型超时而失败。",
        "model": ErrorResponse,
        "content": examples(
            {"上游超时": {"detail": "upstream model request timed out"}}
        ),
    }
}


def question_router(service: QuestionService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.get(
        "/{project_id}/questions",
        summary="列出项目里的问题",
        response_description="这一页的问题，按 id 升序，先生成的在前。",
        responses=PROJECT_NOT_FOUND | INVALID_PAGINATION | INVALID_ID,
    )
    def list_questions(
        project_id: ProjectId,
        literature_id: Annotated[
            UUID | None,
            Query(description="只看这篇文献下文本块的问题。别的项目的编号按空结果处理。"),
        ] = None,
        chunk_id: Annotated[
            UUID | None,
            Query(description="只看这一块文本块的问题。别的项目的编号按空结果处理。"),
        ] = None,
        q: Annotated[
            str | None,
            Query(
                description="问题文本的检索条件：包含这段文字就算命中，不区分大小写。% 和 _ 按字面匹配。"
            ),
        ] = None,
        page: Annotated[
            int | None, Query(description="页码，从 1 开始。不带就是第 1 页。")
        ] = None,
        page_size: Annotated[
            int | None, Query(description="每页几条。不带就是 20，最大 100。")
        ] = None,
    ) -> QuestionListResponse:
        """列出这个项目里的问题，跨文献、跨文本块。

        这是全站「列表按 id 倒序」的两个例外之一：按 id 升序，先生成的在前，
        方便按生成顺序看。项目级文本块列表也按升序。

        每条带 `ga_pair`（生成它的 GA 对；手写的是 null）、`source_name`
        （块上传时的来源文献名称）和 `literature_name`（块当前所属文献；
        文献已删除并保留文本块时是 null）。

        筛选可以组合：

        - `literature_id`：只看这篇文献下文本块的问题。
        - `chunk_id`：只看这一块文本块的问题。
        - `q`：问题文本包含这段文字就算命中，不区分大小写；`%` 和 `_` 按字面匹配。

        分页按全站约定；`total` 是筛选后的总条数。项目不存在返回 404。
        """
        try:
            params = page_params(page, page_size)
            result = service.list(
                project_id,
                QuestionQuery(
                    literature_id=literature_id, chunk_id=chunk_id, text=q
                ),
                params,
            )
        except InvalidPagination as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return QuestionListResponse(
            items=[_json(item) for item in result.items],
            total=result.total,
            page=params.page,
            page_size=params.page_size,
        )

    @router.post(
        "/{project_id}/chunks/{chunk_id}/questions/generate",
        status_code=201,
        summary="给一块文本块生成问题",
        response_description="这次创建的问题、每一对 GA 的结果和请求数/实际数。",
        responses=_CREATE_NOT_FOUND | _GENERATE_INVALID | _GENERATE_UPSTREAM | _GENERATE_TIMEOUT | INVALID_ID,
    )
    def generate_questions(
        project_id: ProjectId, chunk_id: ChunkId, body: GenerateBody
    ) -> QuestionGenerationResponse:
        """用项目当前选中的模型给一块文本块生成问题，生成即落库。

        块所属文献有几个启用的 GA 对，就调几次模型，每次要 `count` 个问题，
        问题分别记在对应的 `ga_pair_id` 上；没有启用对时只调一次，`ga_pair_id` 为空。
        总数 = `count × 启用对数`。

        提示词按这个顺序拼：项目的问题提示词（把 `{{text}}`、`{{count}}` 替换掉）→
        该对的体裁/受众段落 → 输出语言指令 → 固定的 JSON 格式约束。后三段由服务端追加。

        每对独立解析：先剥掉 `<think>` 和 Markdown 代码块，按 JSON 字符串数组读，
        去首尾空白、丢空串、按对去重，多于 `count` 截断、少于收下。
        解析失败时用同样的提示词重试一次；仍失败只记这一对失败，其他对照常落库。
        模型调用本身失败不重试，这一对直接失败。全部对都失败才返回 502；全部是超时返回 504。

        检查顺序：

        | 顺序 | 情况 | 返回 | `detail` |
        | --- | --- | --- | --- |
        | 1 | 项目不存在 | 404 | `project <编号> was not found` |
        | 2 | 文本块不存在或属于别的项目 | 404 | `chunk <编号> was not found` |
        | 3 | 项目没有选中模型 | 422 | `no model is selected` |
        | 4 | `count` 不是 1 到 50 的整数 | 422 | `count must be an integer between 1 and 50` |

        不带 `count` 时按块的正文长度算：`max(1, ceil(字数 / 240))`，再夹在 1 到 50。
        成功返回 201 和创建的问题、每对状态、`requested_count` 和 `created_count`。
        """
        try:
            result = service.generate(project_id, chunk_id, body.count)
        except (ProjectNotFound, ChunkNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (ModelNotSelected, InvalidQuestionCount) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except QuestionGenerationFailed as error:
            status = 504 if error.timed_out else 502
            raise HTTPException(status_code=status, detail=error.detail) from error
        return _generation_json(result)

    @router.post(
        "/{project_id}/questions",
        status_code=201,
        summary="手写新增一个问题",
        response_description="新建的问题。",
        responses=_CREATE_NOT_FOUND | _INVALID | INVALID_ID,
    )
    def create_question(project_id: ProjectId, body: CreateBody) -> QuestionResponse:
        """手写一条问题，挂在路径项目里的一块文本块上。

        文本去掉首尾空白后不能是空的，存的时候去掉首尾空白。
        允许和已有问题文本重复：这是人明确写的，不自动去重（生成接口会按对去重）。

        检查顺序：项目（404）→ 文本块（404）→ 文本（422）。
        返回 201 和新建的问题，`ga_pair` 是 null。
        """
        try:
            created = service.create(project_id, body.chunk_id, body.text)
        except (ProjectNotFound, ChunkNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InvalidQuestionText as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(created)

    @router.patch(
        "/{project_id}/questions/{question_id}",
        summary="改问题文本",
        response_description="改后的问题。",
        responses=QUESTION_NOT_FOUND | _INVALID | INVALID_ID,
    )
    def update_question(
        project_id: ProjectId, question_id: QuestionId, patch: PatchBody
    ) -> QuestionResponse:
        """改一条问题的文本。只能改文本，GA 归属不变。

        文本去掉首尾空白后不能是空的；存的时候去掉首尾空白。
        请求体里出现 `text` 以外的键返回 422（请求校验没过）。
        问题不存在或属于别的项目返回 404。返回 200 和改后的问题。
        """
        try:
            updated = service.update(project_id, question_id, patch.text)
        except (ProjectNotFound, QuestionNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InvalidQuestionText as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(updated)

    @router.delete(
        "/{project_id}/questions/{question_id}",
        status_code=204,
        summary="删除一条问题",
        response_description="已删除，没有响应体。",
        responses=QUESTION_NOT_FOUND | INVALID_ID,
    )
    def delete_question(project_id: ProjectId, question_id: QuestionId) -> None:
        """硬删一条问题，删除后不能撤销。

        成功返回 204，没有响应体。问题不存在或属于别的项目返回 404；
        同一条删第二次也是 404。
        """
        try:
            service.delete(project_id, question_id)
        except (ProjectNotFound, QuestionNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    return router


def _json(view: QuestionView) -> QuestionResponse:
    question = view.question
    return QuestionResponse(
        id=question.id,
        project_id=question.project_id,
        chunk_id=question.chunk_id,
        text=question.text,
        ga_pair=_ga_pair_json(view.ga_pair),
        source_name=view.source_name,
        literature_name=view.literature_name,
        created_at=question.created_at.isoformat(),
    )


def _generation_json(result: QuestionGeneration) -> QuestionGenerationResponse:
    return QuestionGenerationResponse(
        questions=[_json(view) for view in result.questions],
        pairs=[_pair_status_json(status) for status in result.pairs],
        requested_count=result.requested_count,
        created_count=result.created_count,
    )


def _pair_status_json(status: GeneratedPairStatus) -> GeneratedPairResponse:
    return GeneratedPairResponse(
        ga_pair_id=status.ga_pair_id,
        ok=status.ok,
        error=status.error,
    )


def _ga_pair_json(pair: GaPairSummary | None) -> GaPairResponse | None:
    if pair is None:
        return None
    return GaPairResponse(
        id=pair.id,
        genre_title=pair.genre_title,
        audience_title=pair.audience_title,
    )
