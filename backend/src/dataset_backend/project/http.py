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
from dataset_backend.project.domain import (
    InvalidQuestionLanguage,
    InvalidQuestionPrompt,
    Project,
    ProjectNotFound,
    ProjectSettings,
)

ProjectId = Annotated[UUID, Path(description="项目编号。")]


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
    selected_model_id: Annotated[
        UUID | None,
        Field(
            description="当前选中的模型编号。还没配模型，或者选中的模型被删掉时，这个值是 null。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d50"],
        ),
    ]


class ProjectListResponse(PagedResponse[ProjectResponse]):
    """项目列表的分页响应。"""


class ProjectSettingsResponse(BaseModel):
    """项目里影响问题生成的设置。"""

    question_prompt: Annotated[
        str,
        Field(
            description="生效的问题提示词。项目没自定义时是代码里的默认值；服务端在它后面追加输出语言、JSON 输出格式和 GA 指令。",
            examples=["# Role: 文本问题生成专家\n## Text to Analyze:\n{{text}}"],
        ),
    ]
    question_prompt_customized: Annotated[
        bool,
        Field(
            description="问题提示词是不是这个项目自己改过。false 表示用的是代码里的默认值。",
            examples=[False],
        ),
    ]
    question_language: Annotated[
        str,
        Field(
            description="问题输出的语言：`source` 跟随原文，`zh` 中文，`en` 英文。",
            examples=["source"],
        ),
    ]


class ProjectSettingsPatch(BaseModel):
    """改问题提示词或输出语言。没出现的字段不改。"""

    model_config = ConfigDict(extra="forbid")

    question_prompt: Annotated[
        str | None,
        Field(
            description="新的问题提示词，整段替换。必须同时含 `{{text}}` 和 `{{count}}` 两个占位符；写成 null 返回 422。",
            examples=["请根据下面的文本生成 {{count}} 个问题。\n{{text}}"],
        ),
    ] = None
    question_language: Annotated[
        str | None,
        Field(
            description="新的输出语言，只能是 `source`（跟随原文）、`zh`（中文）、`en`（英文）；写成 null 返回 422。",
            examples=["zh"],
        ),
    ] = None


SettingsBody = Annotated[
    ProjectSettingsPatch,
    Body(
        openapi_examples={
            "只改提示词": {
                "value": {"question_prompt": "请根据下面的文本生成 {{count}} 个问题。\n{{text}}"}
            },
            "只改语言": {"value": {"question_language": "en"}},
        }
    ),
]

_SETTINGS_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（带了别的键、字段不是字符串，`detail` 是数组），或者违反了规则（`detail` 是一句话）：提示词缺 `{{text}}` 或 `{{count}}`、语言不是 `source`/`zh`/`en`、字段写成 null。",
        "model": ErrorResponse,
        "content": examples(
            {
                "提示词缺占位符": {
                    "detail": "question prompt must contain {{text}} and {{count}}"
                },
                "语言非法": {"detail": "question_language must be source, zh or en"},
            }
        ),
    }
}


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


_DELETE_INVALID: Responses = {
    422: {
        "description": "路径里的编号不是 UUID，或者 `force_del` 不是布尔值，请求校验没过（`detail` 是数组）。",
        "model": ErrorResponse,
        "content": examples(
            {
                "编号不是 UUID": {
                    "detail": [
                        {
                            "type": "uuid_parsing",
                            "loc": ["path", "project_id"],
                            "msg": "Input should be a valid UUID, invalid character: found `n` at 0",
                            "input": "not-a-uuid",
                            "ctx": {"error": "invalid character: found `n` at 0"},
                        }
                    ]
                },
                "force_del 不是布尔值": {
                    "detail": [
                        {
                            "type": "bool_parsing",
                            "loc": ["query", "force_del"],
                            "msg": "Input should be a valid boolean, unable to interpret input",
                            "input": "maybe",
                        }
                    ]
                },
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
        项目现在没有改名接口；删除默认是逻辑删除，写 `force_del=true` 才连下面的全部内容一起彻底删掉。
        """
        try:
            created = service.create(project.name)
        except InvalidName as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return project_response(created)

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

        不带分页参数给第一页 20 条。`total` 是项目的总条数，已经逻辑删除的项目不出现，
        也不算在 `total` 里。每个项目带 `literature_count`。还没有项目时 `items` 是空数组、`total` 是 0。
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
            items=[project_response(project) for project in result.items],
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

        编号不是 UUID 返回 422；项目不存在或者已经逻辑删除返回 404。
        """
        try:
            project = service.get(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return project_response(project)

    @router.delete(
        "/{project_id}",
        status_code=204,
        summary="删除项目",
        response_description="已删除，没有响应体。",
        responses=PROJECT_NOT_FOUND | _DELETE_INVALID,
    )
    def delete_project(
        project_id: ProjectId,
        force_del: Annotated[
            bool,
            Query(
                description=(
                    "默认 false 只做逻辑删除：项目从列表和所有子资源接口里消失，"
                    "文献、原件、文本块、问题、模型和设置都留在库里，不能再通过接口访问。"
                    "true 时彻底删除：连原件一起删掉项目下的全部内容，不能撤销；"
                    "已经逻辑删除的项目也可以用它按编号清理。"
                )
            ),
        ] = False,
    ) -> None:
        """删除一个项目。默认是逻辑删除，`force_del=true` 是彻底删除。

        | `force_del` | 结果 |
        | --- | --- |
        | 默认 `false` | 项目从列表和所有子资源接口里消失；文献、原件、文本块、问题、模型和设置都留着，不能再通过接口访问 |
        | `true` | 删掉项目行和它下面的全部内容：原始文献和原件、文本块和文本块 metadata、文献 metadata、GA 对、问题、模型配置、项目设置。不能撤销 |

        逻辑删除后不能用普通删除再删一次（404）；彻底删除可以对还在的项目和已经逻辑删除的项目调用，
        只要编号还在。块上还有问题也照删，不按删单篇文献的问题保护规则拒绝。别的项目里的数据不受影响。

        彻底删除先删原件，全部成功后再在一个事务里删库；任一步失败返回 500，项目数据还在，可以重试。

        成功返回 204，没有响应体。
        项目不存在，或者已经逻辑删除且没写 `force_del=true`，返回 404；同一项目彻底删除第二次也是 404。
        编号不是 UUID，或者 `force_del` 不是布尔值，返回 422（请求校验没过，`detail` 是数组）。
        """
        try:
            service.delete(project_id, force_del=force_del)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @router.get(
        "/{project_id}/settings",
        summary="取项目的问题生成设置",
        response_description="生效的问题提示词和输出语言。",
        responses=PROJECT_NOT_FOUND | INVALID_ID,
    )
    def get_settings(project_id: ProjectId) -> ProjectSettingsResponse:
        """取这个项目生效的问题提示词和输出语言。

        问题提示词没自定义时返回代码里的默认值，`question_prompt_customized` 是 `false`；
        自定义过就是 `true`。输出语言没改过时是 `source`（跟随原文）。
        项目不存在返回 404。
        """
        try:
            settings = service.get_settings(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _settings_json(settings)

    @router.patch(
        "/{project_id}/settings",
        summary="改问题提示词或输出语言",
        response_description="改后生效的设置。",
        responses=PROJECT_NOT_FOUND | _SETTINGS_INVALID | INVALID_ID,
    )
    def update_settings(
        project_id: ProjectId, patch: SettingsBody
    ) -> ProjectSettingsResponse:
        """改这个项目的问题提示词或输出语言。请求体里没出现的字段不改。

        - `question_prompt`：整段替换，必须同时含 `{{text}}` 和 `{{count}}` 两个占位符；写成 `null` 返回 422。
          服务端在它后面追加输出语言、JSON 输出格式和 GA 指令，用户改不了这些部分。
        - `question_language`：只能是 `source`（跟随原文）、`zh`（中文）、`en`（英文）；写成 `null` 返回 422。
        - 请求体里出现这两个以外的键，返回 422（请求校验没过）。

        先查项目（404），再校验字段（422）。返回 200 和改后生效的设置，结构和「取项目的问题生成设置」一样。
        """
        try:
            prompt = _prompt_change(patch)
            language = _language_change(patch)
            settings = service.update_settings(project_id, prompt, language)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidQuestionPrompt, InvalidQuestionLanguage) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _settings_json(settings)

    @router.delete(
        "/{project_id}/settings/question-prompt",
        status_code=204,
        summary="恢复默认问题提示词",
        response_description="已恢复，没有响应体。",
        responses=PROJECT_NOT_FOUND | INVALID_ID,
    )
    def reset_question_prompt(project_id: ProjectId) -> None:
        """把项目自定义的问题提示词删掉，恢复到代码里的默认值。没自定义过也返回 204。

        项目不存在返回 404；恢复后不能再撤销。
        """
        try:
            service.reset_question_prompt(project_id)
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    return router


def _prompt_change(patch: ProjectSettingsPatch) -> str | None:
    if "question_prompt" not in patch.model_fields_set:
        return None
    if patch.question_prompt is None:
        raise InvalidQuestionPrompt()
    return patch.question_prompt


def _language_change(patch: ProjectSettingsPatch) -> str | None:
    if "question_language" not in patch.model_fields_set:
        return None
    if patch.question_language is None:
        raise InvalidQuestionLanguage()
    return patch.question_language


def _settings_json(settings: ProjectSettings) -> ProjectSettingsResponse:
    return ProjectSettingsResponse(
        question_prompt=settings.question_prompt,
        question_prompt_customized=settings.question_prompt_customized,
        question_language=settings.question_language,
    )


def project_response(project: Project) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        name=project.name,
        created_at=project.created_at.isoformat(),
        literature_count=project.literature_count,
        selected_model_id=project.selected_model_id,
    )
