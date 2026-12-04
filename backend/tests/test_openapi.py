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


def test_original_download_is_documented_as_binary(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    (content,) = paths[_DOWNLOAD]["get"]["responses"]["200"]["content"].values()

    assert content["schema"] == {"type": "string", "format": "binary"}


def test_original_download_is_documented_like_taking_one_literature(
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
