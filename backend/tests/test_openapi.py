import re

from fastapi.testclient import TestClient

_CHINESE = re.compile(r"[\u4e00-\u9fff]")


def test_every_operation_is_described_in_chinese(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    for path, operations in paths.items():
        for method, operation in operations.items():
            route = f"{method.upper()} {path}"
            assert _CHINESE.search(operation["summary"]), route
            assert _CHINESE.search(operation["description"]), route
            for parameter in operation.get("parameters", []):
                assert parameter.get("description"), f"{route} {parameter['name']}"


def test_every_schema_field_is_described(client: TestClient) -> None:
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    for name, schema in schemas.items():
        for field, field_schema in schema.get("properties", {}).items():
            assert field_schema.get("description"), f"{name}.{field}"


_DOWNLOAD = "/projects/{project_id}/literature/{literature_id}/original"
_ONE_LITERATURE = "/projects/{project_id}/literature/{literature_id}"


def test_download_is_documented_as_binary(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    (content,) = paths[_DOWNLOAD]["get"]["responses"]["200"]["content"].values()

    assert content["schema"] == {"type": "string", "format": "binary"}


def test_download_is_documented_like_taking_one_literature(
    client: TestClient,
) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    download = paths[_DOWNLOAD]["get"]
    literature = paths[_ONE_LITERATURE]["get"]

    assert download["tags"] == ["原始文献"]
    assert download["summary"] == "取原件"
    assert download["parameters"] == literature["parameters"]
    assert {status: download["responses"][status] for status in ("404", "422")} == {
        status: literature["responses"][status] for status in ("404", "422")
    }
    # 取一篇文献只给原件编号，要指向取原件。
    assert "取原件" in literature["description"]


_CHUNKS = "/projects/{project_id}/literature/{literature_id}/chunks"
_ONE_CHUNK = "/projects/{project_id}/literature/{literature_id}/chunks/{chunk_id}"


def test_chunk_routes_are_documented_in_their_own_group(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    upload = paths[_CHUNKS]["post"]
    listed = paths[_CHUNKS]["get"]
    one = paths[_ONE_CHUNK]["get"]
    one_literature = paths[_ONE_LITERATURE]["get"]

    assert upload["tags"] == listed["tags"] == one["tags"] == ["文本块"]
    assert upload["summary"] == "上传一篇文献的全部文本块"
    assert listed["summary"] == "列出一篇文献的全部文本块"
    assert one["summary"] == "取一块文本块"
    # 传块和列块的路径参数说明与取一篇文献逐字相同（同一个 Annotated 类型）。
    assert upload["parameters"] == one_literature["parameters"]
    assert listed["parameters"] == one_literature["parameters"]
    # 取单块多一个块编号参数，编号不是 UUID 的响应复用同一组。
    assert [parameter["name"] for parameter in one["parameters"]] == [
        "project_id",
        "literature_id",
        "chunk_id",
    ]
    assert one["responses"]["422"] == one_literature["responses"]["422"]


def test_delete_and_reupload_document_question_protection(
    client: TestClient,
) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    deleted = paths[_ONE_LITERATURE]["delete"]
    uploaded = paths[_CHUNKS]["post"]

    # 两种删除语义：默认连带删块，keep_chunks=true 保留块和问题并删 GA 对。
    assert "keep_chunks" in deleted["description"]
    assert "GA 对" in deleted["description"]
    assert "问题" in deleted["description"]
    assert "问题" in deleted["responses"]["422"]["description"]
    # 重传被旧块上的问题拦住。
    assert "问题" in uploaded["description"]
    assert "问题" in uploaded["responses"]["422"]["description"]


def test_project_delete_documents_logical_delete_and_force_del(
    client: TestClient,
) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    deleted = paths["/projects/{project_id}"]["delete"]

    assert deleted["summary"] == "删除项目"
    parameters = {parameter["name"]: parameter for parameter in deleted["parameters"]}
    assert set(parameters) == {"project_id", "force_del"}
    force = parameters["force_del"]
    assert force["in"] == "query"
    assert force["schema"]["default"] is False
    assert "逻辑删除" in force["description"]
    assert "彻底删除" in force["description"]
    # 说明里写清两种语义和彻底删除会连原件一起删。
    assert "逻辑删除" in deleted["description"]
    assert "彻底删除" in deleted["description"]
    assert "原件" in deleted["description"]
    assert deleted["responses"]["204"]["description"] == "已删除，没有响应体。"
    assert "404" in deleted["responses"]
    assert "force_del" in deleted["responses"]["422"]["description"]

