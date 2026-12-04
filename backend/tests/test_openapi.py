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
