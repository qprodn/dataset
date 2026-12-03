from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.application import FileService
from dataset_backend.file.domain import ObjectNotFound


def test_import_makes_the_literature_listed_in_the_project(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(
        client,
        project_id,
        "给水泵运行规程",
        "给水泵运行规程.pdf",
        b"%PDF-1.4 pump",
        '{"年份": "2021", "来源": "电厂"}',
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "给水泵运行规程"
    assert body["metadata"] == {"年份": "2021", "来源": "电厂"}
    assert body["project_id"] == project_id
    assert body["original_id"]

    listed = client.get(f"/projects/{project_id}/literature")
    assert listed.status_code == 200
    assert listed.json() == [body]


def test_list_shows_newest_first(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    first = _imported(client, project_id, "锅炉运行规程", "a.txt", b"a")
    second = _imported(client, project_id, "给水泵运行规程", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [second["id"], first["id"]]
    assert [item["name"] for item in listed.json()] == ["给水泵运行规程", "锅炉运行规程"]


def test_each_project_lists_only_its_own_literature(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    pump = _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a")
    _imported(client, grid, "线路巡视记录", "b.txt", b"b")

    power_plant_list = client.get(f"/projects/{power_plant}/literature").json()
    assert [item["id"] for item in power_plant_list] == [pump["id"]]

    grid_list = client.get(f"/projects/{grid}/literature").json()
    assert [item["name"] for item in grid_list] == ["线路巡视记录"]


def test_project_without_literature_lists_nothing(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    other = _project(client, "电网检修记录")
    _imported(client, other, "线路巡视记录", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    assert listed.status_code == 200
    assert listed.json() == []


def test_import_into_a_missing_project_is_not_found(
    client: TestClient, database_url: str
) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    response = _import(client, missing, "给水泵运行规程", "a.txt", b"pump text")

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"
    assert _stored_originals(database_url) == 0


def test_listing_a_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    response = client.get(f"/projects/{missing}/literature")

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"


def test_import_stores_the_original(client: TestClient, file_service: FileService) -> None:
    project_id = _project(client, "电厂规程问答")

    imported = _imported(client, project_id, "给水泵运行规程", "a.txt", b"pump text")

    original_id = imported["original_id"]
    assert isinstance(original_id, str)
    assert file_service.read(UUID(original_id)) == b"pump text"


@pytest.mark.parametrize(
    "filename",
    ["a.pdf", "a.doc", "a.docx", "a.txt", "a.md", "a.json", "a.JSONL"],
)
def test_accepts_the_seven_original_types(client: TestClient, filename: str) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(client, project_id, "规程", filename, b"body")

    assert response.status_code == 201


def test_rejects_other_original_types(client: TestClient, database_url: str) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(client, project_id, "图片", "photo.png", b"png")

    assert response.status_code == 422
    assert response.json()["detail"] == "original type is not accepted"
    assert client.get(f"/projects/{project_id}/literature").json() == []
    assert _stored_originals(database_url) == 0


def test_missing_metadata_is_an_empty_object(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    response = client.post(
        f"/projects/{project_id}/literature",
        data={"name": "汽轮机检修"},
        files={"original": ("a.txt", b"x", "text/plain")},
    )

    assert response.status_code == 201
    assert response.json()["metadata"] == {}


@pytest.mark.parametrize(
    ("metadata", "detail"),
    [
        ('{"年份": 2021}', "metadata must be an object of strings"),
        ('["年份"]', "metadata must be an object of strings"),
        ("not-json", "metadata must be json"),
    ],
)
def test_rejects_metadata_that_is_not_string_pairs(
    client: TestClient, metadata: str, detail: str
) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(client, project_id, "规程", "a.txt", b"x", metadata)

    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert client.get(f"/projects/{project_id}/literature").json() == []


def test_rejects_a_blank_name(client: TestClient, database_url: str) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(client, project_id, "  ", "a.txt", b"x")

    assert response.status_code == 422
    assert response.json()["detail"] == "name is required"
    assert client.get(f"/projects/{project_id}/literature").json() == []
    assert _stored_originals(database_url) == 0


def test_strips_the_name(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    imported = _imported(client, project_id, "  给水泵运行规程  ", "a.txt", b"x")

    assert imported["name"] == "给水泵运行规程"
    listed = client.get(f"/projects/{project_id}/literature").json()
    assert [item["name"] for item in listed] == ["给水泵运行规程"]


def test_duplicate_names_are_separate_literature(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    first = _imported(client, project_id, "锅炉运行规程", "a.txt", b"a")
    second = _imported(client, project_id, "锅炉运行规程", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    assert [item["id"] for item in listed.json()] == [second["id"], first["id"]]
    assert [item["name"] for item in listed.json()] == ["锅炉运行规程", "锅炉运行规程"]


def test_project_list_counts_each_projects_literature(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    _project(client, "电网检修记录")
    _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a")
    _imported(client, power_plant, "锅炉运行规程", "b.txt", b"b")

    listed = client.get("/projects")

    assert listed.status_code == 200
    assert [(item["name"], item["literature_count"]) for item in listed.json()] == [
        ("电网检修记录", 0),
        ("电厂规程问答", 2),
    ]


def test_project_detail_counts_its_literature(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a")

    detail = client.get(f"/projects/{power_plant}")

    assert detail.status_code == 200
    assert detail.json()["literature_count"] == 1


def test_detail_returns_the_literature_of_the_project(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "a.txt", b"pump text")

    detail = client.get(f"/projects/{project_id}/literature/{imported['id']}")

    assert detail.status_code == 200
    assert detail.json() == imported


def test_another_projects_literature_does_not_exist_in_this_project(
    client: TestClient,
) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    grid_literature = _imported(client, grid, "线路巡视记录", "b.txt", b"b")

    base = f"/projects/{power_plant}/literature/{grid_literature['id']}"
    assert client.get(base).status_code == 404
    assert client.patch(base, json={"name": "新名称"}).status_code == 404
    assert client.delete(base).status_code == 404

    unchanged = client.get(f"/projects/{grid}/literature/{grid_literature['id']}")
    assert unchanged.json()["name"] == "线路巡视记录"


def test_missing_literature_in_a_project_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    missing = "00000000-0000-7000-8000-000000000001"

    base = f"/projects/{project_id}/literature/{missing}"
    assert client.get(base).status_code == 404
    assert client.patch(base, json={"name": "规程"}).status_code == 404
    assert client.delete(base).status_code == 404


def test_literature_routes_of_a_missing_project_are_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    base = f"/projects/{missing}/literature/{missing}"
    assert client.get(base).status_code == 404
    assert client.patch(base, json={"name": "规程"}).status_code == 404
    assert client.delete(base).status_code == 404
    assert client.get(base).json()["detail"] == f"project {missing} was not found"


def test_patch_replaces_name_and_metadata(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    created = _imported(client, project_id, "给水泵运行规程", "a.txt", b"x")

    patched = client.patch(
        f"/projects/{project_id}/literature/{created['id']}",
        json={"name": "  新名称  ", "metadata": {"密级": "内部"}},
    )

    assert patched.status_code == 200
    assert patched.json()["name"] == "新名称"
    assert patched.json()["metadata"] == {"密级": "内部"}
    assert patched.json()["original_id"] == created["original_id"]
    assert patched.json()["project_id"] == project_id
    detail = client.get(f"/projects/{project_id}/literature/{created['id']}")
    assert detail.json()["name"] == "新名称"
    assert detail.json()["metadata"] == {"密级": "内部"}


def test_patch_name_keeps_metadata(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    created = _imported(
        client, project_id, "给水泵运行规程", "a.txt", b"x", '{"年份": "2021"}'
    )

    patched = client.patch(
        f"/projects/{project_id}/literature/{created['id']}", json={"name": "新名称"}
    )

    assert patched.status_code == 200
    assert patched.json()["name"] == "新名称"
    assert patched.json()["metadata"] == {"年份": "2021"}


@pytest.mark.parametrize(
    "patch",
    [{"name": "   "}, {"metadata": {"年份": 2021}}, {"metadata": ["年份"]}, {"other": "x"}],
)
def test_patch_keeps_the_literature_when_the_change_is_invalid(
    client: TestClient, patch: dict[str, object]
) -> None:
    project_id = _project(client, "电厂规程问答")
    created = _imported(
        client, project_id, "给水泵运行规程", "a.txt", b"x", '{"年份": "2021"}'
    )

    response = client.patch(
        f"/projects/{project_id}/literature/{created['id']}", json=patch
    )

    assert response.status_code == 422
    detail = client.get(f"/projects/{project_id}/literature/{created['id']}")
    assert detail.json()["name"] == "给水泵运行规程"
    assert detail.json()["metadata"] == {"年份": "2021"}


def test_delete_removes_the_literature_and_its_original(
    client: TestClient, file_service: FileService
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "a.txt", b"pump text")
    original_id = UUID(str(imported["original_id"]))
    assert file_service.read(original_id) == b"pump text"

    deleted = client.delete(f"/projects/{project_id}/literature/{imported['id']}")

    assert deleted.status_code == 204
    assert client.get(f"/projects/{project_id}/literature/{imported['id']}").status_code == 404
    assert client.get(f"/projects/{project_id}/literature").json() == []
    with pytest.raises(ObjectNotFound):
        file_service.read(original_id)


def test_delete_leaves_no_metadata_rows_behind(
    client: TestClient, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(
        client, project_id, "规程", "a.txt", b"x", '{"年份": "2021"}'
    )
    literature_id = UUID(str(imported["id"]))

    deleted = client.delete(f"/projects/{project_id}/literature/{imported['id']}")

    assert deleted.status_code == 204
    with psycopg.connect(database_url, autocommit=True) as connection:
        remaining = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'literature' AND owner_id = %(id)s
            """,
            {"id": literature_id},
        ).fetchone()
    assert remaining == (0,)


def _project(client: TestClient, name: str) -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201
    return created.json()["id"]


def _imported(
    client: TestClient,
    project_id: str,
    name: str,
    filename: str,
    body: bytes,
    metadata: str = "{}",
) -> dict[str, object]:
    response = _import(client, project_id, name, filename, body, metadata)
    assert response.status_code == 201
    return response.json()


def _import(
    client: TestClient,
    project_id: str,
    name: str,
    filename: str,
    body: bytes,
    metadata: str = "{}",
):
    return client.post(
        f"/projects/{project_id}/literature",
        data={"name": name, "metadata": metadata},
        files={"original": (filename, body, "application/octet-stream")},
    )


def _stored_originals(database_url: str) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        remaining = connection.execute("SELECT count(*) FROM file.stored_object").fetchone()
    assert remaining is not None
    return remaining[0]
