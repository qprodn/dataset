from typing import Annotated, Any

from pydantic import BaseModel, Field

type Responses = dict[int | str, dict[str, Any]]


class InvalidRequest(BaseModel):
    """请求校验没通过时，`detail` 数组里的一项。"""

    loc: Annotated[
        list[str | int],
        Field(
            description="出错的位置。第一项是参数在哪（path、query、body），后面依次是字段名和下标。",
            examples=[["body", "name"], ["path", "project_id"]],
        ),
    ]
    msg: Annotated[
        str, Field(description="英文的错误说明。", examples=["Field required"])
    ]
    type: Annotated[
        str, Field(description="错误种类的代号。", examples=["missing", "uuid_parsing"])
    ]
    input: Annotated[Any, Field(description="没通过校验的原值。")] = None
    ctx: Annotated[
        dict[str, Any] | None, Field(description="和错误种类有关的补充信息。")
    ] = None


class ErrorResponse(BaseModel):
    """出错时的响应体。"""

    detail: Annotated[
        str | list[InvalidRequest],
        Field(
            description="违反规则时是一句英文说明，各接口的说明里有对照；请求校验没通过时是数组，每项是一个出错的位置。"
        ),
    ]


def examples(named: dict[str, object]) -> dict[str, Any]:
    """Named response-body examples, placed under the media type's `examples`."""
    return {
        "application/json": {
            "examples": {name: {"value": value} for name, value in named.items()}
        }
    }


INVALID_ID: Responses = {
    422: {
        "description": "路径里的编号不是 UUID，请求校验没过（`detail` 是数组）。",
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
                }
            }
        ),
    }
}

PROJECT_NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在。`detail` 是 `project <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                }
            }
        ),
    }
}

NOT_FOUND: Responses = {
    404: {
        "description": "项目不存在，或者这篇文献不存在、属于别的项目。`detail` 是 `project <编号> was not found` 或 `literature <编号> was not found`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "项目不存在": {
                    "detail": "project 00000000-0000-7000-8000-000000000001 was not found"
                },
                "文献不存在或属于别的项目": {
                    "detail": "literature 00000000-0000-7000-8000-000000000002 was not found"
                },
            }
        ),
    }
}

INVALID_PAGINATION: Responses = {
    422: {
        "description": "分页参数越界：`page` 小于 1，或者 `page_size` 超出 1 到 100。`detail` 是 `page must be at least 1` 或 `page_size must be between 1 and 100`。",
        "model": ErrorResponse,
        "content": examples(
            {
                "page 小于 1": {"detail": "page must be at least 1"},
                "page_size 越界": {
                    "detail": "page_size must be between 1 and 100"
                },
            }
        ),
    }
}
