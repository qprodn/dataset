import json
from collections.abc import Iterator
from typing import Annotated, BinaryIO
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Body, File, Form, HTTPException, Path, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from dataset_backend.errors import (
    INVALID_ID,
    INVALID_PAGINATION,
    NOT_FOUND,
    PROJECT_NOT_FOUND,
    ErrorResponse,
    Responses,
    examples,
)
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.domain import (
    InvalidLiteratureQuery,
    InvalidMetadata,
    Literature,
    LiteratureChange,
    LiteratureHasQuestions,
    LiteratureNotFound,
    UnsupportedOriginal,
    literature_query,
    require_metadata,
)
from dataset_backend.names import InvalidName, require_name
from dataset_backend.pagination import (
    InvalidPagination,
    PagedResponse,
    page_params,
)
from dataset_backend.project.domain import ProjectNotFound

ProjectId = Annotated[UUID, Path(description="文献所属项目的编号。")]
LiteratureId = Annotated[UUID, Path(description="文献编号。")]

_NAME_RULE = "必填，去掉首尾空白后不能是空的，可以和项目里别的文献重名。"
_CHUNK_SIZE = 64 * 1024


class LiteraturePatch(BaseModel):
    """改文献名称或文献 metadata 的请求体。没出现的字段不改。"""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(
            description=f"新的文献名称。{_NAME_RULE}写成 null 返回 422。",
            examples=["给水泵运行规程"],
        ),
    ] = None
    metadata: Annotated[
        object | None,
        Field(
            description="新的文献 metadata，整份替换，不是合并。要传键和值都是字符串的对象，传 {} 就是清空。写成 null 返回 422。",
            examples=[{"年份": "2021", "来源": "电厂"}, {}],
        ),
    ] = None


PatchBody = Annotated[
    LiteraturePatch,
    Body(
        openapi_examples={
            "只改名称": {"value": {"name": "给水泵运行规程"}},
            "只改文献 metadata": {
                "value": {"metadata": {"年份": "2021", "来源": "电厂"}}
            },
            "清空文献 metadata": {"value": {"metadata": {}}},
        }
    ),
]


class LiteratureResponse(BaseModel):
    """接口返回的一篇原始文献。"""

    id: Annotated[
        UUID,
        Field(
            description="文献编号，UUID。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4e"],
        ),
    ]
    project_id: Annotated[
        UUID,
        Field(
            description="所属项目的编号。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4c"],
        ),
    ]
    name: Annotated[str, Field(description="文献名称。", examples=["给水泵运行规程"])]
    metadata: Annotated[
        dict[str, str],
        Field(
            description="文献 metadata，键和值都是字符串。没有就是空对象。",
            examples=[{"年份": "2021", "来源": "电厂"}],
        ),
    ]
    original_id: Annotated[
        UUID,
        Field(
            description="原件的编号。一篇文献恰好一份原件，不与别的文献共用。",
            examples=["019b3f60-3c3a-7cc1-9d2e-5f8a1b2c3d4f"],
        ),
    ]
    created_at: Annotated[
        str,
        Field(
            description="导入时间。UTC，ISO 8601，形如 2026-12-04T08:00:00.123456+00:00。",
            examples=["2026-12-04T08:00:00.123456+00:00"],
        ),
    ]
    updated_at: Annotated[
        str,
        Field(
            description="最后一次改名称或文献 metadata 的时间，UTC，ISO 8601。没改过就和 created_at 相同。",
            examples=["2026-12-04T09:30:00.000001+00:00"],
        ),
    ]


class LiteratureListResponse(PagedResponse[LiteratureResponse]):
    """文献检索的分页响应。"""


_IMPORT_INVALID: Responses = {
    422: {
        "description": "请求没通过校验（缺了必填字段、`project_id` 不是 UUID，`detail` 是数组），或者违反了规则（`detail` 是一句话）：文献名称是空的、文献 metadata 不是 JSON 或不是字符串键值对、原件的类型不接受。检查的顺序见接口说明。",
        "model": ErrorResponse,
        "content": examples(
            {
                "缺了必填字段": {
                    "detail": [
                        {
                            "type": "missing",
                            "loc": ["body", "original"],
                            "msg": "Field required",
                            "input": None,
                        }
                    ]
                },
                "违反规则": {"detail": "name is required"},
            }
        ),
    }
}
_SEARCH_INVALID: Responses = {
    422: {
        "description": "`project_id` 不是 UUID（请求校验没过，`detail` 是数组），或者检索条件不合规：`metadata_key` 和 `metadata_value` 个数不等，或者一对里只填了一半（`detail` 是 `metadata key and value must both be set`）。",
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
                "检索条件不合规": {"detail": "metadata key and value must both be set"},
            }
        ),
    }
}
_PATCH_INVALID: Responses = {
    422: {
        "description": "请求体没通过校验（带了别的键、`name` 不是字符串，`detail` 是数组），或者违反了规则（`detail` 是一句话）：`name` 或 `metadata` 写成了 null、文献名称是空的、文献 metadata 不是字符串键值对。",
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
                "违反规则": {"detail": "name is required"},
            }
        ),
    }
}
_DELETE_INVALID: Responses = {
    422: {
        "description": (
            "请求校验没过（路径里的编号不是 UUID、`keep_chunks` 不是布尔值，`detail` 是数组），"
            "或者违反了规则（`detail` 是一句话）：这篇文献有文本块带着问题，默认的连带删除会"
            "把问题一起带走。`keep_chunks=true` 不受这一条限制。"
        ),
        "model": ErrorResponse,
        "content": examples(
            {
                "keep_chunks 不是布尔值": {
                    "detail": [
                        {
                            "type": "bool_parsing",
                            "loc": ["query", "keep_chunks"],
                            "msg": "Input should be a valid boolean, unable to interpret input",
                            "input": "maybe",
                        }
                    ]
                },
                "块上有问题": {
                    "detail": "literature has chunks with questions; delete the questions first"
                },
            }
        ),
    }
}
_ORIGINAL_BYTES: Responses = {
    200: {
        "content": {
            "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}
        },
    }
}


def literature_router(service: LiteratureService) -> APIRouter:
    router = APIRouter(prefix="/projects")

    @router.post(
        "/{project_id}/literature",
        status_code=201,
        summary="导入原始文献",
        response_description="新建的文献。",
        responses=PROJECT_NOT_FOUND | _IMPORT_INVALID,
    )
    def import_literature(
        project_id: ProjectId,
        name: str = Form(description=f"文献名称。{_NAME_RULE}"),
        metadata: str = Form(
            "{}",
            description='文献 metadata，一段 JSON 文本，内容是键和值都是字符串的对象。不填按 "{}" 处理，就是没有文献 metadata。',
            examples=['{"年份": "2021", "来源": "电厂"}'],
        ),
        original: UploadFile = File(
            description="原件。类型只看文件名后缀，接受 .pdf .doc .docx .txt .md .json .jsonl，不区分大小写。"
        ),
    ) -> LiteratureResponse:
        """把一份文件存成这个项目里的一篇原始文献。

        导入只存下这篇文献、它的文献 metadata 和它的原件。不切出文本块，也不调用模型（ADR 0018）。

        请求是 `multipart/form-data`。缺了必填字段（`name` 传空字符串也算缺）、`project_id` 不是 UUID，属于请求校验没过，直接返回 422，`detail` 是数组。
        字段过了校验之后，按下面的顺序检查，前一条不过就不再往后查：

        | 顺序 | 情况 | 返回 | `detail` |
        | --- | --- | --- | --- |
        | 1 | `metadata` 不是合法的 JSON | 422 | `metadata must be json` |
        | 2 | 项目不存在 | 404 | `project <编号> was not found` |
        | 3 | `name` 只有空白（比如一个空格） | 422 | `name is required` |
        | 4 | `metadata` 不是键和值都是字符串的对象 | 422 | `metadata must be an object of strings` |
        | 5 | `original` 的文件名后缀不在接受范围内 | 422 | `original type is not accepted` |

        几条规则：

        - 原件的类型只看文件名后缀，不读内容。没有后缀的按不接受处理。
        - `metadata` 的 JSON 文本里同一个键出现多次时不报错，后面的覆盖前面的。
        - 文献名称可以和项目里别的文献重名。同一份文件要在两个项目里用，各导一次，算两篇原始文献、两份原件。
        - 经线上入口（Caddy）时请求体上限 200MB，超出返回 413。

        返回 201 和新建的文献，结构和「取一篇文献」一样。
        """
        try:
            parsed_metadata = json.loads(metadata)
            filename = original.filename or ""
            literature = service.ingest(
                project_id=project_id,
                name=name,
                metadata=parsed_metadata,
                original_name=filename,
                body=original.file.read(),
            )
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=422, detail="metadata must be json") from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata, UnsupportedOriginal) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.get(
        "/{project_id}/literature",
        summary="检索项目里的原始文献",
        response_description="这一页符合条件的文献，按 id 倒序，新的在前；带命中的总条数和页码。",
        responses=PROJECT_NOT_FOUND | _SEARCH_INVALID | INVALID_PAGINATION,
    )
    def list_literature(
        project_id: ProjectId,
        name: Annotated[
            str | None,
            Query(
                description="文献名称的检索条件：名称里包含这段文字就算命中，区分大小写。去掉首尾空白，去掉后是空白的就不管名称。% 和 _ 按字面匹配。",
                examples=["规程"],
            ),
        ] = None,
        metadata_key: Annotated[
            list[str],
            Query(
                description="要满足的文献 metadata 条件的键，和 metadata_value 按位置一一对应。同一个参数写多次就是多个条件。",
                examples=["年份"],
            ),
        ] = [],
        metadata_value: Annotated[
            list[str],
            Query(
                description="要满足的文献 metadata 条件的值，和 metadata_key 按位置一一对应，精确匹配。",
                examples=["2021"],
            ),
        ] = [],
        metadata_has: Annotated[
            list[str],
            Query(
                description="文献 metadata 里要有这些键，值不限。同一个参数写多次就是多个条件。",
                examples=["来源"],
            ),
        ] = [],
        without_ga_pairs: Annotated[
            bool | None,
            Query(
                description="只看还一对 GA 对都没有的文献。`true` 时有启用或停用的对都不算；不带或 `false` 不筛。给批量补齐 GA 对用。",
            ),
        ] = None,
        page: Annotated[
            int | None,
            Query(description="页码，从 1 开始。不带就是第 1 页。"),
        ] = None,
        page_size: Annotated[
            int | None,
            Query(description="每页几条。不带就是 20，最大 100。"),
        ] = None,
    ) -> LiteratureListResponse:
        """在一个项目里检索原始文献：按文献名称和这篇文献当前的文献 metadata 找。

        三个条件可以任意组合，同时给出时要全部满足。结果按 id 倒序，新的在前
        （id 是 uuid7，前缀带毫秒时间戳；分页的约定见总述）。
        `total` 是满足检索条件的总条数，不分页；`page` 超出总页数不报错，`items` 是空数组。
        项目不存在返回 404；没有符合条件的文献时 `items` 是空数组、`total` 是 0。

        - `name`：名称里包含这段文字就算命中，区分大小写。`%` 和 `_` 按字面匹配，不当通配符。
        - `metadata_key` 和 `metadata_value`：一对就是一条「这个键的值正好是这个」的条件，精确匹配，匹配时不去掉首尾空白。
          第 1 个 key 对第 1 个 value，第 2 个对第 2 个，以此类推。
          两个参数的个数必须相等；每一对要么都填，要么都空（都空的这对不算条件），只填一半就不合规。
        - `metadata_has`：文献 metadata 里有这些键，值不限。空白的忽略。
        - `without_ga_pairs`：写 `true` 时只返回还一对 GA 对都没有的文献，有停用对也不算「没有」。

        检索条件不合规返回 422，`detail` 是 `metadata key and value must both be set`；
        分页参数越界也返回 422，`detail` 见总述。

        例：找的是名称里含「规程」、`年份` 的值是 `2021`、并且记了 `来源` 这个键的文献。

        ```
        GET /projects/{project_id}/literature?name=规程&metadata_key=年份&metadata_value=2021&metadata_has=来源
        ```

        例：找还没有 GA 对的文献。

        ```
        GET /projects/{project_id}/literature?without_ga_pairs=true
        ```
        """
        try:
            query = literature_query(
                name, metadata_key, metadata_value, metadata_has, without_ga_pairs
            )
            params = page_params(page, page_size)
            result = service.list(project_id, query, params)
        except InvalidLiteratureQuery as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except InvalidPagination as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except ProjectNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return LiteratureListResponse(
            items=[_json(item) for item in result.items],
            total=result.total,
            page=params.page,
            page_size=params.page_size,
        )

    @router.get(
        "/{project_id}/literature/{literature_id}",
        summary="取一篇文献",
        response_description="这篇文献。",
        responses=NOT_FOUND | INVALID_ID,
    )
    def get_literature(
        project_id: ProjectId, literature_id: LiteratureId
    ) -> LiteratureResponse:
        """取一篇文献的名称、文献 metadata 和原件编号。

        项目不存在、文献不存在，或者这篇文献属于别的项目，都返回 404。
        这里只返回原件的编号，原件的字节由「取原件」返回。
        """
        try:
            literature = service.get(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return _json(literature)

    @router.get(
        "/{project_id}/literature/{literature_id}/original",
        summary="取原件",
        response_class=StreamingResponse,
        response_description="导入时存下的原件，响应体是它的字节。这里按二进制记，实际的媒体类型见响应头 `Content-Type`。",
        responses=NOT_FOUND | INVALID_ID | _ORIGINAL_BYTES,
    )
    def get_original(
        project_id: ProjectId, literature_id: LiteratureId
    ) -> Response:
        """取一篇原始文献的原件：导入时存下的那份字节，一次整份返回，不支持断点续传。

        响应头说明这份原件，三个值都是导入时记下的，不随文献改名而变：

        | 响应头 | 值 |
        | --- | --- |
        | `Content-Type` | 按文件名后缀记下的媒体类型 |
        | `Content-Length` | 原件的字节数 |
        | `Content-Disposition` | `attachment`，文件名是导入时的原始文件名 |

        原始文件名里带路径（比如 `锅炉/规程.txt`）时，文件名只取最后一段，这里是 `规程.txt`。
        原始文件名含非 ASCII 字符（比如中文）时，文件名按 RFC 5987 用 `filename*` 传，另给一个只含 ASCII 字符的 `filename` 作为退路。

        经线上入口（Caddy）时，要求了压缩的响应会被压缩，不再带 `Content-Length`；要核对字节数就不要要求压缩，请求头写 `Accept-Encoding: identity`。

        项目不存在、文献不存在，或者这篇文献属于别的项目，都返回 404，和「取一篇文献」一样。

        文献还在、它的原件的记录或对象却已经不在，属于数据损坏，返回 500。
        """
        try:
            stored, stream = service.open_original(project_id, literature_id)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        return StreamingResponse(
            _chunks(stream),
            headers={
                "Content-Type": stored.media_type,
                "Content-Length": str(stored.size_bytes),
                "Content-Disposition": _attachment(stored.original_name),
            },
        )

    @router.patch(
        "/{project_id}/literature/{literature_id}",
        summary="改文献名称或文献 metadata",
        response_description="改后的文献。",
        responses=NOT_FOUND | _PATCH_INVALID,
    )
    def update_literature(
        project_id: ProjectId, literature_id: LiteratureId, patch: PatchBody
    ) -> LiteratureResponse:
        """改一篇文献的名称或文献 metadata。请求体里没出现的字段不改。

        - `name`：新的文献名称，规则同导入。写成 `null` 返回 422。
        - `metadata`：新的文献 metadata，整份替换，不是合并。传 `{}` 就是清空。不是键和值都是字符串的对象，或者写成 `null`，返回 422。
        - 请求体里出现这两个以外的键，返回 422（请求校验没过）。

        名称和文献 metadata 都和现在一样时，不写库，`updated_at` 不变。

        返回 200 和改后的文献，结构和「取一篇文献」一样。
        """
        try:
            change = _change(patch)
            literature = service.update(project_id, literature_id, change)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (InvalidName, InvalidMetadata) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        return _json(literature)

    @router.delete(
        "/{project_id}/literature/{literature_id}",
        status_code=204,
        summary="删除一篇文献",
        response_description="已删除，没有响应体。",
        responses=NOT_FOUND | _DELETE_INVALID,
    )
    def delete_literature(
        project_id: ProjectId,
        literature_id: LiteratureId,
        keep_chunks: Annotated[
            bool,
            Query(
                description=(
                    "要不要保留这篇文献的文本块。默认 false，连同文本块和这些块的文本块"
                    " metadata 一起删；只要有一块带着问题就整体返回 422，要先删问题。"
                    "true 时文本块和问题都留下，每块记着上传时的来源文献名称，不再挂在"
                    "任何文献下，也不能再通过接口访问；文献的 GA 对随文献删掉，问题上的"
                    " `ga_pair_id` 置空。"
                )
            ),
        ] = False,
    ) -> None:
        """删除一篇原始文献和它的 GA 对。连带删掉文献 metadata 和原件，删除后不能撤销。

        两种语义，由 `keep_chunks` 选：

        | `keep_chunks` | 文本块和问题 | 文献、文献 metadata、原件、GA 对 |
        | --- | --- | --- |
        | 默认 `false` | 文本块全部删掉；**只要有一块带着问题就整体失败**，什么都不动，要先删问题 | 全部删掉 |
        | `true` | 文本块和问题都留下，问题上的 `ga_pair_id` 置空 | 全部删掉 |

        默认的连带删除遇到带问题的块时返回 422，`detail` 是
        `literature has chunks with questions; delete the questions first`；
        块、问题和文献都原样保留，删掉那些问题后可以重试。
        `keep_chunks=true` 不受这条限制：块留下，每块记着上传时的来源文献名称；
        GA 对随文献删掉，已有问题不删，只把归属置空。

        成功返回 204，没有响应体。
        项目不存在、文献不存在，或者这篇文献属于别的项目，都返回 404；同一篇删第二次也是 404。
        路径里的编号不是 UUID，或者 `keep_chunks` 不是布尔值，返回 422（请求校验没过，`detail` 是数组）；
        文献有块带着问题且没有写 `keep_chunks=true`，也返回 422（`detail` 是一句话）。
        """
        try:
            service.delete(project_id, literature_id, keep_chunks=keep_chunks)
        except (ProjectNotFound, LiteratureNotFound) as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except LiteratureHasQuestions as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    return router


def _change(patch: LiteraturePatch) -> LiteratureChange:
    name: str | None = None
    metadata: dict[str, str] | None = None
    if "name" in patch.model_fields_set:
        if patch.name is None:
            raise InvalidName()
        name = require_name(patch.name)
    if "metadata" in patch.model_fields_set:
        metadata = require_metadata(patch.metadata)
    return LiteratureChange(name=name, metadata=metadata)


def _chunks(stream: BinaryIO) -> Iterator[bytes]:
    """按块读一个流，读完或者读的过程中出了错都把流关掉：Starlette 不会关交给它的内容。"""
    try:
        while chunk := stream.read(_CHUNK_SIZE):
            yield chunk
    finally:
        stream.close()


def _attachment(name: str) -> str:
    """把原始文件名拼成 `Content-Disposition: attachment` 的值，只取最后一段路径。

    文件名全是能放进引号里的 ASCII 字符时只用 `filename`；否则另按 RFC 5987 用 `filename*` 传原名，
    `filename` 里把放不进去的字符各换成 1 个下划线，作为退路。
    """
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    ascii_name = "".join(
        c if c.isascii() and c.isprintable() and c not in '"\\' else "_" for c in name
    )
    if ascii_name == name:
        return f'attachment; filename="{name}"'
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name, safe='')}"


def _json(literature: Literature) -> LiteratureResponse:
    return LiteratureResponse(
        id=literature.id,
        project_id=literature.project_id,
        name=literature.name,
        metadata=literature.metadata,
        original_id=literature.original_id,
        created_at=literature.created_at.isoformat(),
        updated_at=literature.updated_at.isoformat(),
    )
