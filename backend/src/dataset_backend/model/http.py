from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.errors import (
    INVALID_ID,
    PROJECT_NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.llm.domain import LlmError
from dataset_backend.llm.http import llm_http_error
from dataset_backend.literature.http import ProjectId
from dataset_backend.model.application import ModelService
from dataset_backend.model.domain import (
    InvalidModelField,
    ModelChange,
    ModelNotFound,
    ProjectModel,
)
from dataset_backend.project.domain import ProjectNotFound
from dataset_backend.project.http import ProjectResponse, project_response

ModelId = Annotated[UUID, Path(description="模型编号。")]

MODEL_NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在，或者这个模型不存在、属于别的项目。`detail` 是 `project <编号> was not found` 或 `model <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "模型不存在或属于别的项目": {
                    "detail": "model 00000000-0000-7000-8000-000000000002 was not found"
                },
            }
        ),
    }
}

_FIELD_RULE = "必填，去掉首尾空白后不能是空的。"


class ModelCreate(BaseModel):
    """新建模型的请求体。"""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        Field(
            description=f"显示名称，用来在界面里区分模型。{_FIELD_RULE}",
            examples=["本地 Qwen"],
        ),
    ]
    base_url: Annotated[
        str,
        Field(
            description=f"OpenAI 兼容接口的地址，要带 /v1 这一段。{_FIELD_RULE}",
            examples=["http://localhost:11434/v1"],
        ),
    ]
    api_key: Annotated[
        str,
        Field(
            description=f"接口密钥。{_FIELD_RULE}只写不回显。",
            examples=["sk-..."],
        ),
    ]
    model_name: Annotated[
        str,
        Field(
            description=f"模型名，调用时原样发给接口。{_FIELD_RULE}",
            examples=["qwen2.5"],
        ),
    ]


CreateBody = Annotated[
    ModelCreate,
    Body(
        openapi_examples={
            "本地 OpenAI 兼容端点": {
                "value": {
                    "name": "本地 Qwen",
                    "base_url": "http://localhost:11434/v1",
                    "api_key": "sk-...",
                    "model_name": "qwen2.5",
                }
            }
        }
    ),
]


class ModelPatch(BaseModel):
    """改模型的请求体。没出现的字段不改。"""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(description=f"新的显示名称。{_FIELD_RULE}写成 null 返回 422。", examples=["本地 Qwen"]),
    ] = None
    base_url: Annotated[
        str | None,
        Field(
            description=f"新的接口地址。{_FIELD_RULE}写成 null 返回 422。",
            examples=["http://localhost:11434/v1"],
        ),
    ] = None
    api_key: Annotated[
        str | None,
        Field(
            description="新的接口密钥。留空或没带表示不改，返回里也永远不带它。",
            examples=["sk-..."],
        ),
    ] = None
    model_name: Annotated[
        str | None,
        Field(
            description=f"新的模型名。{_FIELD_RULE}写成 null 返回 422。",
            examples=["qwen2.5"],
        ),
    ] = None


PatchBody = Annotated[
    ModelPatch,
    Body(
        openapi_examples={
            "只改名称": {"value": {"name": "本地 Qwen"}},
            "换一个密钥": {"value": {"api_key": "sk-..."}},
        }
    ),
]


class SelectedModelBody(BaseModel):
    """选中一个模型的请求体。"""

    model_config = ConfigDict(extra="forbid")

    model_id: Annotated[
        UUID,
        Field(
            description="要选中的模型编号。模型必须属于路径里的项目。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d50"],
        ),
    ]


SelectedBody = Annotated[
    SelectedModelBody,
    Body(openapi_examples={"选中一个模型": {"value": {"model_id": "019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d50"}}}),
]


class ModelResponse(BaseModel):
    """接口返回的一个模型。永远不带密钥。"""

    id: Annotated[
        UUID,
        Field(
            description="模型编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d50"],
        ),
    ]
    project_id: Annotated[
        UUID,
        Field(
            description="所属项目的编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4c"],
        ),
    ]
    name: Annotated[
        str, Field(description="显示名称。", examples=["本地 Qwen"])
    ]
    base_url: Annotated[
        str,
        Field(
            description="OpenAI 兼容接口的地址。",
            examples=["http://localhost:11434/v1"],
        ),
    ]
    model_name: Annotated[
        str, Field(description="调用时原样发给接口的模型名。", examples=["qwen2.5"])
    ]
    created_at: Annotated[
        str,
        Field(
            description="添加时间。UTC，ISO 8601，形如 2026-12-04T08:00:00.123456+00:00。",
            examples=["2026-12-04T08:00:00.123456+00:00"],
        ),
    ]
    updated_at: Annotated[
        str,
        Field(
            description="最后一次修改的时间。UTC，ISO 8601。没改过就和 created_at 相同。",
            examples=["2026-12-04T09:30:00.000001+00:00"],
        ),
    ]


class ConnectivityResponse(BaseModel):
    """连通性测试的结果。"""

    ok: Annotated[
        bool,
        Field(description="上游回了一个完整的响应就是 true。", examples=[True]),
    ]
    latency_ms: Annotated[
        float,
        Field(
            description="这次最小请求花的时间，毫秒。",
            examples=[238.5],
        ),
    ]


_UPSTREAM_FAILED: Responses = {
    502: {
        "description": "上游模型调用失败：鉴权被拒、服务端错误、连不上，或者连通性测试超时。`detail` 带上游状态码和简短原因，不带请求体和密钥。",
        "model": ErrorResponse,
        "content": examples(
            {
                "鉴权被拒": {"detail": "upstream model rejected the request (status 401)"},
                "上游超时": {"detail": "upstream model request timed out"},
            }
        ),
    }
}

_MODEL_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（缺了字段、带了别的键、字段不是字符串，`detail` 是数组），或者名称/地址/密钥/模型名去掉首尾空白后是空的（`detail` 是 `<字段> is required`）。检查顺序见接口说明。",
        "model": ErrorResponse,
        "content": examples(
            {
                "名称是空的": {"detail": "name is required"},
                "密钥是空的": {"detail": "api_key is required"},
            }
        ),
    }
}


def model_router(service: ModelService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.get(
        "/{project_id}/models",
        summary="列出项目的模型",
        response_description="这个项目的全部模型，按 id 升序；没有就是空数组。",
        responses=PROJECT_NOT_FOUND | INVALID_ID,
    )
    def list_models(project_id: ProjectId) -> list[ModelResponse]:
        """列出这个项目配置的全部模型，按 id 升序。

        响应里没有 `api_key`，密钥只写不回显。项目不存在返回 404；还没配模型就是空数组。
        """
        try:
            models = service.list(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return [_json(model) for model in models]

    @router.post(
        "/{project_id}/models",
        status_code=201,
        summary="添加模型",
        response_description="新建的模型，不带密钥。",
        responses=PROJECT_NOT_FOUND | _MODEL_INVALID | INVALID_ID,
    )
    def create_model(project_id: ProjectId, body: CreateBody) -> ModelResponse:
        """给项目添加一个 OpenAI 兼容的模型。

        请求体四个字段都必填，去掉首尾空白后不能是空的，存的时候去掉首尾空白。
        请求体没通过校验（缺字段、带了别的键、字段不是字符串）返回 422，`detail` 是数组。
        字段过了校验之后，按下面的顺序检查，前一条不过就不再往后查：

        | 顺序 | 情况 | 返回 | `detail` |
        | --- | --- | --- | --- |
        | 1 | 项目不存在 | 404 | `project <编号> was not found` |
        | 2 | `name` 只有空白 | 422 | `name is required` |
        | 3 | `base_url` 只有空白 | 422 | `base_url is required` |
        | 4 | `api_key` 只有空白 | 422 | `api_key is required` |
        | 5 | `model_name` 只有空白 | 422 | `model_name is required` |

        项目还没有模型时，新添加的这个自动成为当前选中的模型；之后添加的不改选中。
        返回 201 和新建的模型，响应里没有 `api_key`。
        """
        try:
            model = service.create(
                project_id,
                name=body.name,
                base_url=body.base_url,
                api_key=body.api_key,
                model_name=body.model_name,
            )
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InvalidModelField as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(model)

    @router.patch(
        "/{project_id}/models/{model_id}",
        summary="改模型",
        response_description="改后的模型，不带密钥。",
        responses=MODEL_NOT_FOUND | _MODEL_INVALID | INVALID_ID,
    )
    def update_model(
        project_id: ProjectId, model_id: ModelId, patch: PatchBody
    ) -> ModelResponse:
        """改一个模型的名称、地址、密钥或模型名。请求体里没出现的字段不改。

        `api_key` 留空（空字符串）或没带表示不改，其他字段留空返回 422。
        请求体里出现这四个以外的键，返回 422（请求校验没过）。
        检查顺序：项目（404）→ 模型（404）→ 字段（422）。

        返回 200 和改后的模型，响应里没有 `api_key`。
        """
        try:
            model = service.update(project_id, model_id, _change(patch))
        except (ProjectNotFound, ModelNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except InvalidModelField as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(model)

    @router.post(
        "/{project_id}/models/{model_id}/test",
        summary="测试模型连通性",
        response_description="上游回了一个完整响应，带这次请求的耗时。",
        responses=MODEL_NOT_FOUND | _UPSTREAM_FAILED | INVALID_ID,
    )
    def test_model(project_id: ProjectId, model_id: ModelId) -> ConnectivityResponse:
        """用这条模型配置发一次最小的 chat 请求，确认地址、密钥和模型名能用。

        请求内容是固定的一句话，成功返回 200 和这次请求的毫秒数。
        鉴权被拒、上游服务端错误、连不上都返回 502；连通性测试超时也按 502 报。
        `detail` 只带上游状态码和简短原因，不带请求体和密钥。
        项目不存在、模型不存在或属于别的项目返回 404。
        """
        try:
            latency = service.test_connection(project_id, model_id)
        except (ProjectNotFound, ModelNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except LlmError as error:
            raise llm_http_error(error, timeout_status=502) from error
        return ConnectivityResponse(ok=True, latency_ms=latency)

    @router.delete(
        "/{project_id}/models/{model_id}",
        status_code=204,
        summary="删除模型",
        response_description="已删除，没有响应体。",
        responses=MODEL_NOT_FOUND | INVALID_ID,
    )
    def delete_model(project_id: ProjectId, model_id: ModelId) -> None:
        """删除一个模型。

        删的是当前选中的模型时，项目的选中状态清空；删别的模型不影响当前选中。
        删除后不能撤销。成功返回 204，没有响应体。
        项目不存在、模型不存在或属于别的项目返回 404。
        """
        try:
            service.delete(project_id, model_id)
        except (ProjectNotFound, ModelNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @router.put(
        "/{project_id}/selected-model",
        summary="选中模型",
        response_description="改后的项目，`selected_model_id` 是这次选中的模型。",
        responses=MODEL_NOT_FOUND | INVALID_ID,
    )
    def select_model(project_id: ProjectId, body: SelectedBody) -> ProjectResponse:
        """把项目当前使用的模型换成请求体里的这一个。

        之后的问题生成和 GA 对生成都用这个模型；生成请求本身不带模型编号。
        模型不存在或属于别的项目返回 404，`detail` 是 `model <编号> was not found`。
        返回 200 和改后的项目。
        """
        try:
            project = service.select(project_id, body.model_id)
        except (ProjectNotFound, ModelNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return project_response(project)

    return router


def _change(patch: ModelPatch) -> ModelChange:
    name = None
    base_url = None
    model_name = None
    if "name" in patch.model_fields_set:
        if patch.name is None:
            raise InvalidModelField("name")
        name = patch.name
    if "base_url" in patch.model_fields_set:
        if patch.base_url is None:
            raise InvalidModelField("base_url")
        base_url = patch.base_url
    if "model_name" in patch.model_fields_set:
        if patch.model_name is None:
            raise InvalidModelField("model_name")
        model_name = patch.model_name
    api_key = patch.api_key if "api_key" in patch.model_fields_set else None
    return ModelChange(
        name=name,
        base_url=base_url,
        api_key=api_key,
        model_name=model_name,
    )


def _json(model: ProjectModel) -> ModelResponse:
    return ModelResponse(
        id=model.id,
        project_id=model.project_id,
        name=model.name,
        base_url=model.base_url,
        model_name=model.model_name,
        created_at=model.created_at.isoformat(),
        updated_at=model.updated_at.isoformat(),
    )
