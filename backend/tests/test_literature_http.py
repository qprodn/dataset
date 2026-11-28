from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.domain import ObjectNotFound


def test_ingest_makes_the_literature_retrievable(client: TestClient) -> None:
    created = client.post(
        "/literature",
        data={"name": "给水泵运行规程", "metadata": '{"年份": "2021", "来源": "电厂"}'},
        files={"original": ("给水泵运行规程.pdf", b"%PDF-1.4 pump", "application/pdf")},
    )

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "给水泵运行规程"
    assert body["metadata"] == {"年份": "2021", "来源": "电厂"}
    assert body["original_id"]

    detail = client.get(f"/literature/{body['id']}")
    assert detail.status_code == 200
    assert detail.json() == body


def test_duplicate_names_are_separate_literature(client: TestClient) -> None:
    first = _ingest(client, "锅炉运行规程", "a.txt", b"a")
    second = _ingest(client, "锅炉运行规程", "b.txt", b"b")

    listed = client.get("/literature")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [second["id"], first["id"]]
    assert [item["name"] for item in listed.json()] == ["锅炉运行规程", "锅炉运行规程"]


@pytest.mark.parametrize(
    "filename",
    ["a.pdf", "a.doc", "a.docx", "a.txt", "a.md", "a.json", "a.JSONL"],
)
def test_accepts_the_seven_original_types(client: TestClient, filename: str) -> None:
    response = _post(client, "规程", filename, b"body", "{}")
    assert response.status_code == 201


def test_rejects_other_original_types(client: TestClient) -> None:
    response = _post(client, "图片", "photo.png", b"png", "{}")
    assert response.status_code == 422
    assert client.get("/literature").json() == []


def test_json_bytes_are_not_read_as_metadata(client: TestClient) -> None:
    response = _post(
        client,
        "记录",
        "records.jsonl",
        '{"年份": "1"}\n{"年份": "2"}\n'.encode(),
        '{"来源": "电厂"}',
    )
    assert response.status_code == 201
    assert response.json()["metadata"] == {"来源": "电厂"}


def test_missing_metadata_is_an_empty_object(client: TestClient) -> None:
    response = client.post(
        "/literature",
        data={"name": "汽轮机检修"},
        files={"original": ("a.txt", b"x", "text/plain")},
    )
    assert response.status_code == 201
    assert response.json()["metadata"] == {}


@pytest.mark.parametrize("metadata", ['{"年份": 2021}', '["年份"]', "not-json"])
def test_rejects_metadata_that_is_not_string_pairs(client: TestClient, metadata: str) -> None:
    response = _post(client, "规程", "a.txt", b"x", metadata)
    assert response.status_code == 422
    assert client.get("/literature").json() == []


def test_metadata_key_may_be_an_empty_string(client: TestClient) -> None:
    response = _post(client, "规程", "a.txt", b"x", '{"": "电厂"}')
    assert response.status_code == 201
    assert response.json()["metadata"] == {"": "电厂"}


def test_rejects_a_blank_name(client: TestClient) -> None:
    response = _post(client, "  ", "a.txt", b"x", "{}")
    assert response.status_code == 422
    assert client.get("/literature").json() == []


def test_patch_replaces_name_and_metadata(client: TestClient) -> None:
    created = _ingest(client, "给水泵运行规程", "a.txt", b"x")

    patched = client.patch(
        f"/literature/{created['id']}",
        json={"name": "  新名称  ", "metadata": {"密级": "内部"}},
    )

    assert patched.status_code == 200
    assert patched.json()["name"] == "新名称"
    assert patched.json()["metadata"] == {"密级": "内部"}
    assert patched.json()["original_id"] == created["original_id"]
    detail = client.get(f"/literature/{created['id']}")
    assert detail.json()["name"] == "新名称"
    assert detail.json()["metadata"] == {"密级": "内部"}


def test_patch_name_keeps_metadata(client: TestClient) -> None:
    created = _post(client, "给水泵运行规程", "a.txt", b"x", '{"年份": "2021"}')
    assert created.status_code == 201

    patched = client.patch(f"/literature/{created.json()['id']}", json={"name": "新名称"})

    assert patched.status_code == 200
    assert patched.json()["name"] == "新名称"
    assert patched.json()["metadata"] == {"年份": "2021"}


def test_delete_removes_the_literature_and_its_original(client: TestClient, file_service) -> None:
    created = _ingest(client, "给水泵运行规程", "a.txt", b"pump text")
    raw_original_id = created["original_id"]
    assert isinstance(raw_original_id, str)
    original_id = UUID(raw_original_id)
    assert file_service.read(original_id) == b"pump text"

    deleted = client.delete(f"/literature/{created['id']}")

    assert deleted.status_code == 204
    assert client.get(f"/literature/{created['id']}").status_code == 404
    with pytest.raises(ObjectNotFound):
        file_service.read(original_id)


def test_missing_literature_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"
    assert client.get(f"/literature/{missing}").status_code == 404
    assert client.delete(f"/literature/{missing}").status_code == 404
    assert client.patch(f"/literature/{missing}", json={"name": "规程"}).status_code == 404


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def _ingest(client: TestClient, name: str, filename: str, body: bytes) -> dict[str, object]:
    response = _post(client, name, filename, body, "{}")
    assert response.status_code == 201
    return response.json()


def _post(client: TestClient, name: str, filename: str, body: bytes, metadata: str):
    return client.post(
        "/literature",
        data={"name": name, "metadata": metadata},
        files={"original": (filename, body, "application/octet-stream")},
    )
