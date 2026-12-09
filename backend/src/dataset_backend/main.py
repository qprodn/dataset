import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from dataset_backend.chunk.application import ChunkService
from dataset_backend.chunk.http import chunk_router
from dataset_backend.chunk.infrastructure import PostgresChunkRepository
from dataset_backend.file.application import FileService
from dataset_backend.file.config import build_object_store
from dataset_backend.file.domain import ObjectStore
from dataset_backend.file.infrastructure import PostgresObjectRepository
from dataset_backend.ga.application import GaPairService
from dataset_backend.ga.http import ga_pair_router
from dataset_backend.ga.infrastructure import PostgresGaPairRepository
from dataset_backend.literature.application import LiteratureService
from dataset_backend.literature.http import literature_router
from dataset_backend.literature.infrastructure import PostgresLiteratureRepository
from dataset_backend.llm.domain import LlmClientFactory
from dataset_backend.llm.sdk import OpenAiLlmClientFactory
from dataset_backend.model.application import ModelService
from dataset_backend.model.http import model_router
from dataset_backend.model.infrastructure import PostgresModelRepository
from dataset_backend.project.application import ProjectService
from dataset_backend.project.http import project_router
from dataset_backend.project.infrastructure import PostgresProjectRepository
from dataset_backend.question.application import QuestionService
from dataset_backend.question.http import question_router
from dataset_backend.question.infrastructure import PostgresQuestionRepository
from dataset_backend.schema import apply_schema


DESCRIPTION = """数据集制作的后端接口。现在有项目的增删查、项目里的原始文献、原始文献下的文本块、项目级文本块列表（只读，带问题数）、项目的问题生成设置和模型配置、挂在文献上的 GA 对（体裁与受众对）、单块问题生成，以及手写问题的增删改查；删除项目默认是逻辑删除，写 `force_del=true` 才连原件一起彻底删掉。批量生成由前端逐块调用，没有服务端任务。答案、领域标签和导出还没有做成接口。

**约定**

- 接口入口：线上是 `/dataset/api`，本页的 Try it out 会自动带上（见 Servers）。没有鉴权。
- 编号都是 UUID，放在路径里。
- 时间都是 UTC，ISO 8601 格式，形如 `2026-12-04T08:00:00.123456+00:00`。
- 列表接口分页：请求带 `page`（页码，从 1 开始，默认 1）和 `page_size`（每页几条，默认 20，最大 100）；响应是 `{"items": 本页内容, "total": 命中的总条数, "page": 当前页码, "page_size": 本页条数}`。排序一律按 id 倒序：id 是 uuid7，前缀带毫秒时间戳，等于新的在前（同一毫秒里的几条相对顺序不定；id 全序，翻页不重不漏）。只有两个例外，都按 id 升序、先生成的在前：问题列表，以及项目级文本块列表（先按文献编号，再按块编号）。`page` 超出总页数不报错，`items` 是空数组、`total` 照常；`page` 小于 1 或 `page_size` 超出 1 到 100 返回 422。
- 出错时响应体是 `{"detail": ...}`。`detail` 的原文是英文，各接口的说明里列了每种情况和对应的原文：
  - **404**：编号不存在，或者项目已经逻辑删除。别的项目里的模型、文献、文本块、GA 对和问题一律当作不存在；一块文本块不属于路径里这篇文献、一对 GA 不属于路径里这篇文献时，也当作不存在。
  - **422**：请求校验没过（`detail` 是数组），或者违反了规则（`detail` 是一句话），比如名称是空的、文献 metadata 不是字符串键值对、原件的类型不接受、检索条件不合规、分页参数越界、文本块数组是空的、块的正文是空白、GA 对的标题是空的、问题文本是空的、生成题数 `count` 不在 1 到 50、提示词缺 `{{text}}` 或 `{{count}}`、输出语言不是 `source`/`zh`/`en`、文献没有文本块、没有选中模型；文献的文本块上还有问题时，默认的删文献和文本块整组重传也会被拒绝。
  - **502**：上游模型调用失败：鉴权被拒、服务端错误、连不上。`detail` 只带上游状态码和简短原因，不带请求体和密钥。GA 对生成和连通性测试的超时也按 502 报。
  - **504**：上游模型超时。问题生成按这个报；GA 对生成和连通性测试的超时按 502 报。
- **密钥和模型配置**：模型的地址、密钥和模型名存在项目里，接口永远只写不回显；生成请求不带模型编号，服务端用项目当前选中的模型。模型调用失败不会把请求体、提示词或密钥写进错误。
- **问题生成**：每个启用的 GA 对调一次模型，题数是 `count` 乘以启用对数（没有启用对时调一次）；每对独立落库，解析失败重试一次，部分对失败仍返回 201 并在 `pairs` 里标出，全部失败才 502。生成即落库，没有预览。批量生成由前端逐块调用、并发 3，关页面会停，没有服务端任务。
- **GA 对**：整组手写保存和覆盖重生成都会整组替换，已有问题不删，只把 `ga_pair_id` 置空；追加不替换，已有归属不变。停用只影响之后的生成，删除会清空引用。

**名称和 metadata 的规则**

- **名称**（项目和原始文献共用）：必填，去掉首尾空白后不能是空的，可以重名。
- **metadata**：键和值都是字符串的对象；同一个东西上一个键只有一个值。

**常见的调用顺序**

1. `POST /projects` 新建项目
2. `POST /projects/{project_id}/literature` 往项目里导入原始文献
3. `POST /projects/{project_id}/literature/{literature_id}/chunks` 上传这篇文献的全部文本块
4. `GET /projects/{project_id}/literature/{literature_id}/chunks` 列出这些文本块
5. `GET /projects/{project_id}/literature/{literature_id}/original` 取原件
6. `PATCH /projects/{project_id}/literature/{literature_id}` 改名称或文献 metadata
7. `DELETE /projects/{project_id}/literature/{literature_id}` 删除（默认连带删它的文本块；块上有问题要先删问题，或者写 `keep_chunks=true` 保留块）
8. `POST /projects/{project_id}/models` 添加模型；项目还没有模型时第一个自动选中
9. `GET /projects/{project_id}/models` 列模型；`PATCH`/`DELETE /projects/{project_id}/models/{model_id}` 改或删；`POST .../models/{model_id}/test` 测连通性
10. `PUT /projects/{project_id}/selected-model` 换当前使用的模型
11. `GET /projects/{project_id}/settings` 看生效的问题提示词和输出语言；`PATCH` 改；`DELETE .../settings/question-prompt` 恢复默认提示词
12. `PUT /projects/{project_id}/literature/{literature_id}/ga-pairs` 手写整组保存 GA 对；`POST .../ga-pairs/generate` 用选中的模型生成 5 对（追加或覆盖）
13. `GET /projects/{project_id}/literature/{literature_id}/ga-pairs` 列对；`PATCH .../ga-pairs/{ga_pair_id}` 启停；`DELETE .../ga-pairs/{ga_pair_id}` 删除
14. `GET /projects/{project_id}/literature?without_ga_pairs=true` 找还没有 GA 对的文献
15. `GET /projects/{project_id}/chunks` 看项目里所有文本块和它们的问题数
16. `POST /projects/{project_id}/chunks/{chunk_id}/questions/generate` 给一块文本块生成问题
17. `POST /projects/{project_id}/questions` 手写问题；`GET /projects/{project_id}/questions` 列问题和筛问题；`PATCH`/`DELETE /projects/{project_id}/questions/{question_id}` 改文本或删除
18. `DELETE /projects/{project_id}` 删除项目：默认逻辑删除，项目从所有接口里消失，数据留在库里；写 `force_del=true` 彻底删除文献、原件、文本块、GA 对、问题、模型配置和设置，不能撤销
"""

TAGS = [
    {
        "name": "项目",
        "description": "项目是一次制作，原始文献都在项目里。现在能新建、列出、取单个、删除项目；项目不改名。删除默认是逻辑删除：项目从所有接口里消失，数据留在库里，可以在界面上删除但不能在界面上恢复；写 `force_del=true` 才彻底删掉文献、原件、文本块和文本块 metadata、文献 metadata、GA 对、问题、模型配置和设置，块上还有问题也照删。项目还挂着两个生成用的配置：模型（含当前选中的模型）和问题生成设置（问题提示词、输出语言），分别见「模型配置」和这里的设置接口。",
    },
    {
        "name": "原始文献",
        "description": "原始文献只属于一个项目，导入、检索、取原件、改名称和文献 metadata、删除都在项目内做。别的项目里的文献编号一律当作不存在。删除时会连它的 GA 对一起删；默认连带删它的文本块，块上有问题就整体拒绝，要先删问题，也可以写 `keep_chunks=true` 保留块和问题、只把问题的 GA 归属置空。文献列表可以只筛还没有 GA 对的文献，给批量补齐用。",
    },
    {
        "name": "文本块",
        "description": "文本块由外部程序切好，整批上传到一篇原始文献下面，重传整组覆盖。旧块上还有问题时整组重传返回 422，旧批次原样保留，要先删问题。列出和取单块都在文献内做；删除文献默认连带删块，也可以选择保留，保留的块记着上传时的来源文献名称。项目级块列表（`GET /projects/{project_id}/chunks`）跨文献只读，带 `question_count` 和当前文献名称，按文献编号、块编号升序，是全站倒序约定的两个例外之一；另一个是问题列表。",
    },
    {
        "name": "GA 对",
        "description": "GA 对（体裁与受众对）挂在原始文献上，给问题生成放大用。可以手写整组保存、用项目当前选中的模型生成 5 对（追加或覆盖）、启停和删除。整组替换和覆盖重生成会清空已有问题上的 GA 归属，问题本身保留；停用只影响之后的生成，删除同样只清空引用。",
    },
    {
        "name": "问题",
        "description": "问题挂在文本块上，属于项目。可以给一块文本块按 GA 对生成问题，也可以手写、改文本、删除和按文献/文本块/关键词筛。生成即落库；每对独立，部分对失败仍返回已生成的问题。问题列表按 id 升序，是全站倒序约定的两个例外之一；另一个是项目级文本块列表。",
    },
    {
        "name": "模型配置",
        "description": "每个项目自己配置 OpenAI 兼容的模型，可以有多个，其中一个是当前选中的。问题生成和 GA 对生成都用选中的这个模型；可以发一次最小请求测连通性。密钥只写不回显，响应和错误里都不带。",
    },
    {"name": "健康检查", "description": "探活。"},
]


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    apply_schema(app.state.database_url)
    yield


def create_app(
    database_url: str,
    object_store: ObjectStore,
    llm_client_factory: LlmClientFactory | None = None,
) -> FastAPI:
    files = FileService(PostgresObjectRepository(database_url), object_store)
    project = ProjectService(PostgresProjectRepository(database_url), files)
    literature = LiteratureService(PostgresLiteratureRepository(database_url), files, project)
    chunk_repository = PostgresChunkRepository(database_url)
    chunks = ChunkService(
        chunk_repository, literature, project
    )
    llm_clients = llm_client_factory or OpenAiLlmClientFactory()
    model_repository = PostgresModelRepository(database_url)
    models = ModelService(
        model_repository,
        project,
        llm_clients,
    )
    ga_pair_repository = PostgresGaPairRepository(database_url)
    questions = QuestionService(
        PostgresQuestionRepository(database_url),
        project,
        chunk_repository,
        ga_pair_repository,
        model_repository,
        llm_clients,
    )
    ga_pairs = GaPairService(
        ga_pair_repository,
        literature,
        chunks,
        project,
        model_repository,
        llm_clients,
    )
    app = FastAPI(
        title="数据集制作 API",
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=_lifespan,
    )
    app.state.database_url = database_url
    app.include_router(literature_router(literature), tags=["原始文献"])
    app.include_router(chunk_router(chunks), tags=["文本块"])
    app.include_router(model_router(models), tags=["模型配置"])
    app.include_router(ga_pair_router(ga_pairs), tags=["GA 对"])
    app.include_router(question_router(questions), tags=["问题"])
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
