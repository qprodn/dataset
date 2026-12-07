from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from dataset_backend.errors import (
    INVALID_ID,
    NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.ga.application import GaPairService
from dataset_backend.ga.domain import (
    GaPair,
    GaPairInput,
    GaPairNotFound,
    InvalidGaPairField,
    LiteratureHasNoChunks,
    ModelNotSelected,
)
from dataset_backend.literature.domain import LiteratureNotFound
from dataset_backend.literature.http import LiteratureId, ProjectId
from dataset_backend.llm.domain import LlmError
from dataset_backend.project.domain import ProjectNotFound

GaPairId = Annotated[UUID, Path(description="GA 对编号。")]

_PAIR_NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在，文献不存在或属于别的项目，或者这对 GA 不存在、属于别的文献。`detail` 是 `project <编号> was not found`、`literature <编号> was not found` 或 `ga pair <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "文献不存在或属于别的项目": {
                    "detail": "literature 00000000-0000-7000-8000-000000000002 was not found"
                },
                "GA 对不存在或属于别的文献": {
                    "detail": "ga pair 00000000-0000-7000-8000-000000000003 was not found"
                },
            }
        ),
    }
}

_PUT_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（缺了字段、带了别的键、字段类型不对，`detail` 是数组），或者违反了规则（`detail` 是一句话）：`genre_title` 或 `audience_title` 去掉首尾空白后是空的。检查顺序见接口说明。",
        "model": ErrorResponse,
        "content": examples(
            {
                "请求体没通过校验": {
                    "detail": [
                        {
                            "type": "extra_forbidden",
                            "loc": ["body", "pairs", 0, "other"],
                            "msg": "Extra inputs are not permitted",
                            "input": "x",
                        }
                    ]
                },
                "体裁标题是空的": {"detail": "genre_title is required"},
                "受众标题是空的": {"detail": "audience_title is required"},
            }
        ),
    }
}

_PATCH_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（带了别的键、没带 `is_active`、`is_active` 不是布尔值，`detail` 是数组）。",
        "model": ErrorResponse,
        "content": examples(
            {
                "带了别的键": {
                    "detail": [
                        {
                            "type": "extra_forbidden",
                            "loc": ["body", "genre_title"],
                            "msg": "Extra inputs are not permitted",
                            "input": "改标题",
                        }
                    ]
                }
            }
        ),
    }
}

_GENERATE_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（`mode` 不是 `append` 或 `overwrite`，`detail` 是数组），或者违反了规则（`detail` 是一句话）：文献还没有文本块、项目没有选中模型。检查顺序见接口说明。",
        "model": ErrorResponse,
        "content": examples(
            {
                "文献没有文本块": {"detail": "literature has no chunks"},
                "没有选中模型": {"detail": "no model is selected"},
            }
        ),
    }
}

_UPSTREAM_FAILED: Responses = {
    502: {
        "description": "上游模型调用失败：鉴权被拒、服务端错误、连不上或超时。`detail` 带上游状态码和简短原因，不带请求体和密钥。失败时不写兜底对、不重试。",
        "model": ErrorResponse,
        "content": examples(
            {
                "鉴权被拒": {"detail": "upstream model rejected the request (status 401)"},
                "上游超时": {"detail": "upstream model request timed out"},
                "上游服务端错误": {"detail": "upstream model failed (status 500)"},
            }
        ),
    }
}


class GaPairFields(BaseModel):
    """一组要保存的体裁和受众。"""

    model_config = ConfigDict(extra="forbid")

    genre_title: Annotated[
        str,
        Field(
            description="体裁标题。去掉首尾空白后不能是空的；数组顺序就是保存后的 `pair_number` 顺序。",
            examples=["培训材料"],
        ),
    ]
    genre_desc: Annotated[
        str,
        Field(
            description="体裁描述，2 到 3 句话；可以不填，默认是空字符串。",
            examples=["讲操作，面向刚入厂的新员工。"],
        ),
    ] = ""
    audience_title: Annotated[
        str,
        Field(
            description="受众标题。去掉首尾空白后不能是空的。",
            examples=["新员工"],
        ),
    ]
    audience_desc: Annotated[
        str,
        Field(
            description="受众描述，2 到 3 句话；可以不填，默认是空字符串。",
            examples=["刚入厂，需要从零开始熟悉设备。"],
        ),
    ] = ""
    is_active: Annotated[
        StrictBool,
        Field(
            description="保存后是否启用。默认 `true`；停用的对不影响已有问题，只是之后的生成不再用它。",
            examples=[True],
        ),
    ] = True


class GaPairGroup(BaseModel):
    """整组替换 GA 对的请求体。"""

    model_config = ConfigDict(extra="forbid")

    pairs: Annotated[
        list[GaPairFields],
        Field(
            description="要保存的全部对，按数组顺序从 1 开始重排 `pair_number`。传空数组就是清空这篇文献的所有对。",
        ),
    ]


GroupBody = Annotated[
    GaPairGroup,
    Body(
        openapi_examples={
            "保存两组": {
                "value": {
                    "pairs": [
                        {
                            "genre_title": "培训材料",
                            "genre_desc": "讲操作，面向刚入厂的新员工。",
                            "audience_title": "新员工",
                            "audience_desc": "刚入厂，需要从零开始熟悉设备。",
                            "is_active": True,
                        },
                        {
                            "genre_title": "考试",
                            "genre_desc": "考规程里的关键步骤。",
                            "audience_title": "持证人员",
                            "audience_desc": "已有操作经验，需要定期复证。",
                            "is_active": True,
                        },
                    ]
                }
            },
            "清空全部": {"value": {"pairs": []}},
        }
    ),
]


class GaPairPatch(BaseModel):
    """改一对 GA 的启用状态。"""

    model_config = ConfigDict(extra="forbid")

    is_active: Annotated[
        StrictBool,
        Field(description="新的启用状态。`true` 表示之后的生成会用它，`false` 表示暂时不用。", examples=[False]),
    ]


PatchBody = Annotated[
    GaPairPatch,
    Body(openapi_examples={"停用一对": {"value": {"is_active": False}}}),
]


class GaPairGenerate(BaseModel):
    """AI 生成 GA 对的请求体。"""

    model_config = ConfigDict(extra="forbid")

    mode: Annotated[
        Literal["append", "overwrite"],
        Field(
            description="`append` 在现有对后面加 5 对；`overwrite` 先清空现有对，再写入新的 5 对（已有问题的 GA 归属会被清空）。",
            examples=["append"],
        ),
    ]


GenerateBody = Annotated[
    GaPairGenerate,
    Body(
        openapi_examples={
            "追加 5 对": {"value": {"mode": "append"}},
            "覆盖重生成": {"value": {"mode": "overwrite"}},
        }
    ),
]


class GaPairResponse(BaseModel):
    """接口返回的一对 GA。"""

    id: Annotated[
        UUID,
        Field(
            description="GA 对编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d60"],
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
            description="所属原始文献的编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4e"],
        ),
    ]
    pair_number: Annotated[
        int,
        Field(
            description="在这篇文献里的序号，从 1 开始；整组替换和覆盖重生成会重排。",
            examples=[1],
        ),
    ]
    genre_title: Annotated[
        str, Field(description="体裁标题。", examples=["培训材料"])
    ]
    genre_desc: Annotated[
        str,
        Field(
            description="体裁描述；没填就是空字符串。",
            examples=["讲操作，面向刚入厂的新员工。"],
        ),
    ]
    audience_title: Annotated[
        str, Field(description="受众标题。", examples=["新员工"])
    ]
    audience_desc: Annotated[
        str,
        Field(
            description="受众描述；没填就是空字符串。",
            examples=["刚入厂，需要从零开始熟悉设备。"],
        ),
    ]
    is_active: Annotated[
        bool,
        Field(
            description="是否启用。停用的对不影响已有问题，只是之后的生成不再用它。",
            examples=[True],
        ),
    ]
    created_at: Annotated[
        str,
        Field(
            description="创建时间。UTC，ISO 8601，形如 2026-12-05T08:00:00.123456+00:00。",
            examples=["2026-12-05T08:00:00.123456+00:00"],
        ),
    ]
    updated_at: Annotated[
        str,
        Field(
            description="最后一次修改的时间，UTC，ISO 8601。没改过就和 created_at 相同。",
            examples=["2026-12-05T08:00:00.123456+00:00"],
        ),
    ]


def ga_pair_router(service: GaPairService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.get(
        "/{project_id}/literature/{literature_id}/ga-pairs",
        summary="列出一篇文献的 GA 对",
        response_description="这篇文献的全部 GA 对，按 pair_number 升序；一对都没有就是空数组。",
        responses=NOT_FOUND | INVALID_ID,
    )
    def list_ga_pairs(
        project_id: ProjectId, literature_id: LiteratureId
    ) -> list[GaPairResponse]:
        """按 `pair_number` 升序列出一篇文献的 GA 对。

        这个列表不分页：一对文献的对数不设上限，返回全部。
        项目不存在、文献不存在或属于别的项目返回 404；还没有对时返回空数组。
        """
        try:
            pairs = service.list(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [_json(pair) for pair in pairs]

    @router.put(
        "/{project_id}/literature/{literature_id}/ga-pairs",
        summary="整组替换 GA 对",
        response_description="替换后的全部 GA 对，pair_number 从 1 开始。",
        responses=NOT_FOUND | _PUT_INVALID | INVALID_ID,
    )
    def replace_ga_pairs(
        project_id: ProjectId, literature_id: LiteratureId, body: GroupBody
    ) -> list[GaPairResponse]:
        """整组替换这篇文献的 GA 对：删掉旧对，按提交顺序重建。

        这是一个事务。旧对连同它们的编号一起消失，新对的 `id` 全部换新，
        `pair_number` 按数组顺序从 1 重排；传空数组就是清空全部对。
        已有问题不删，只把引用旧对的 `ga_pair_id` 置空（ADR 0022）。

        检查顺序：项目（404）→ 文献（404）→ 每对的标题（422，按数组顺序）。
        请求体里出现 `pairs` 以外的键、每对里出现五个字段以外的键，返回 422（请求校验没过）。
        返回 200 和替换后的全部对。
        """
        try:
            pairs = service.replace_all(project_id, literature_id, _inputs(body))
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InvalidGaPairField as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return [_json(pair) for pair in pairs]

    @router.post(
        "/{project_id}/literature/{literature_id}/ga-pairs/generate",
        status_code=201,
        summary="用 AI 生成 5 对 GA 对",
        response_description="生成后的全部 GA 对：append 是原有的加新的，overwrite 只有新的 5 对。",
        responses=NOT_FOUND | _GENERATE_INVALID | _UPSTREAM_FAILED | INVALID_ID,
    )
    def generate_ga_pairs(
        project_id: ProjectId, literature_id: LiteratureId, body: GenerateBody
    ) -> list[GaPairResponse]:
        """用项目当前选中的模型给这篇文献生成 5 对 GA 对。

        输入是这篇文献所有文本块的正文按块编号拼接，截断到 50,000 字。
        提示词按项目的输出语言选：`en` 用英文版；`source` 和 `zh` 用中文版，
        `source` 另外要求用与原文相同的语言。模型返回按 JSON 数组解析。

        解析失败或有效对不足 5 对时，用 5 对通用兜底补到 5 对（按输出语言选中/英文版）；
        多于 5 对只取前 5 对。模型调用本身失败返回 502：不写兜底、不重试、库里不新增对。

        `append` 在现有对后面加 5 对，`pair_number` 接着排，已有对和问题归属不变；
        `overwrite` 先整组替换，已有问题的 `ga_pair_id` 置空，问题保留。

        检查顺序：项目（404）→ 文献（404）→ 文献有没有文本块（422）→
        有没有选中模型（422）→ 调模型（502）。成功返回 201 和生成后的全部对。
        """
        try:
            pairs = service.generate(project_id, literature_id, body.mode)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (LiteratureHasNoChunks, ModelNotSelected) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except LlmError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        return [_json(pair) for pair in pairs]

    @router.patch(
        "/{project_id}/literature/{literature_id}/ga-pairs/{ga_pair_id}",
        summary="改 GA 对的启用状态",
        response_description="改后的一对 GA。",
        responses=_PAIR_NOT_FOUND | _PATCH_INVALID | INVALID_ID,
    )
    def update_ga_pair(
        project_id: ProjectId,
        literature_id: LiteratureId,
        ga_pair_id: GaPairId,
        patch: PatchBody,
    ) -> GaPairResponse:
        """只改一对 GA 的 `is_active`，别的字段都不动。

        停用只影响之后的问题生成；已有问题保留对它的引用。请求体里出现 `is_active`
        以外的键、写成字符串之类不是布尔值，返回 422（请求校验没过）。
        项目、文献或这一对不存在（或属于别的项目/文献）返回 404。返回 200 和改后的对。
        """
        try:
            pair = service.set_active(
                project_id, literature_id, ga_pair_id, patch.is_active
            )
        except (ProjectNotFound, LiteratureNotFound, GaPairNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(pair)

    @router.delete(
        "/{project_id}/literature/{literature_id}/ga-pairs/{ga_pair_id}",
        status_code=204,
        summary="删除一对 GA",
        response_description="已删除，没有响应体。",
        responses=_PAIR_NOT_FOUND | INVALID_ID,
    )
    def delete_ga_pair(
        project_id: ProjectId, literature_id: LiteratureId, ga_pair_id: GaPairId
    ) -> None:
        """删除一对 GA。

        问题不删，只把引用这一对的 `ga_pair_id` 置空。删除后不能撤销；剩下的对
        保留原来的 `pair_number`，不重排。成功返回 204，没有响应体。
        项目、文献或这一对不存在（或属于别的项目/文献）返回 404；同一对删第二次也是 404。
        """
        try:
            service.delete(project_id, literature_id, ga_pair_id)
        except (ProjectNotFound, LiteratureNotFound, GaPairNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    return router


def _inputs(group: GaPairGroup) -> list[GaPairInput]:
    return [
        GaPairInput(
            genre_title=pair.genre_title,
            genre_desc=pair.genre_desc,
            audience_title=pair.audience_title,
            audience_desc=pair.audience_desc,
            is_active=pair.is_active,
        )
        for pair in group.pairs
    ]


def _json(pair: GaPair) -> GaPairResponse:
    return GaPairResponse(
        id=pair.id,
        project_id=pair.project_id,
        literature_id=pair.literature_id,
        pair_number=pair.pair_number,
        genre_title=pair.genre_title,
        genre_desc=pair.genre_desc,
        audience_title=pair.audience_title,
        audience_desc=pair.audience_desc,
        is_active=pair.is_active,
        created_at=pair.created_at.isoformat(),
        updated_at=pair.updated_at.isoformat(),
    )
