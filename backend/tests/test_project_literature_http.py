import io
import time
from email.message import Message
from email.utils import collapse_rfc2231_value
from pathlib import Path
from typing import BinaryIO, cast
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.application import FileService
from dataset_backend.file.domain import ObjectNotFound, ObjectStore
from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.main import create_app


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
    page = listed.json()
    assert page["items"] == [body]
    assert page["total"] == 1


def test_list_shows_newest_first(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    first = _imported(client, project_id, "锅炉运行规程", "a.txt", b"a")
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证后导入的 id 一定更大
    second = _imported(client, project_id, "给水泵运行规程", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [item["id"] for item in items] == [second["id"], first["id"]]
    assert [item["name"] for item in items] == ["给水泵运行规程", "锅炉运行规程"]
    assert listed.json()["total"] == 2


def test_each_project_lists_only_its_own_literature(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    pump = _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a")
    _imported(client, grid, "线路巡视记录", "b.txt", b"b")

    power_plant_list = client.get(f"/projects/{power_plant}/literature").json()
    assert [item["id"] for item in power_plant_list["items"]] == [pump["id"]]

    grid_list = client.get(f"/projects/{grid}/literature").json()
    assert [item["name"] for item in grid_list["items"]] == ["线路巡视记录"]


def test_project_without_literature_lists_nothing(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    other = _project(client, "电网检修记录")
    _imported(client, other, "线路巡视记录", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    assert listed.status_code == 200
    assert listed.json()["items"] == []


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
    assert client.get(f"/projects/{project_id}/literature").json()["items"] == []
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


def test_json_bytes_are_not_read_as_metadata(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(
        client,
        project_id,
        "记录",
        "records.jsonl",
        '{"年份": "1"}\n{"年份": "2"}\n'.encode(),
        '{"来源": "电厂"}',
    )

    assert response.status_code == 201
    assert response.json()["metadata"] == {"来源": "电厂"}


def test_metadata_key_may_be_an_empty_string(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    imported = _imported(client, project_id, "规程", "a.txt", b"x", '{"": "电厂"}')

    assert imported["metadata"] == {"": "电厂"}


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
    assert client.get(f"/projects/{project_id}/literature").json()["items"] == []


def test_rejects_a_blank_name(client: TestClient, database_url: str) -> None:
    project_id = _project(client, "电厂规程问答")

    response = _import(client, project_id, "  ", "a.txt", b"x")

    assert response.status_code == 422
    assert response.json()["detail"] == "name is required"
    assert client.get(f"/projects/{project_id}/literature").json()["items"] == []
    assert _stored_originals(database_url) == 0


def test_strips_the_name(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    imported = _imported(client, project_id, "  给水泵运行规程  ", "a.txt", b"x")

    assert imported["name"] == "给水泵运行规程"
    listed = client.get(f"/projects/{project_id}/literature").json()
    assert [item["name"] for item in listed["items"]] == ["给水泵运行规程"]


def test_duplicate_names_are_separate_literature(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    first = _imported(client, project_id, "锅炉运行规程", "a.txt", b"a")
    time.sleep(0.002)  # 同上：隔开毫秒
    second = _imported(client, project_id, "锅炉运行规程", "b.txt", b"b")

    listed = client.get(f"/projects/{project_id}/literature")

    items = listed.json()["items"]
    assert [item["id"] for item in items] == [second["id"], first["id"]]
    assert [item["name"] for item in items] == ["锅炉运行规程", "锅炉运行规程"]


def test_project_list_counts_each_projects_literature(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证后建的项目排在前面
    _project(client, "电网检修记录")
    _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a")
    _imported(client, power_plant, "锅炉运行规程", "b.txt", b"b")

    listed = client.get("/projects")

    assert listed.status_code == 200
    page = listed.json()
    assert [(item["name"], item["literature_count"]) for item in page["items"]] == [
        ("电网检修记录", 0),
        ("电厂规程问答", 2),
    ]
    assert page["total"] == 2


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
    assert client.get(f"/projects/{project_id}/literature").json()["items"] == []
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


def test_search_matches_name_substring_and_exact_metadata(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(
        client, project_id, "给水泵运行规程", "other.pdf", b"pump",
        '{"年份": "2021", "来源": "电厂"}',
    )
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证导入顺序就是 id 顺序
    _imported(
        client, project_id, "给水泵检修", "给水泵运行规程.pdf", b"repair", '{"年份": "2021"}'
    )
    time.sleep(0.002)
    _imported(
        client, project_id, "锅炉运行规程", "boiler.txt", b"boiler",
        '{"来源": "电厂", "年份": "2020"}',
    )

    by_name = client.get(_base(project_id), params={"name": "给水泵"})
    assert by_name.status_code == 200
    assert [item["name"] for item in by_name.json()["items"]] == [
        "给水泵检修",
        "给水泵运行规程",
    ]
    assert by_name.json()["total"] == 2

    by_year = client.get(
        _base(project_id), params={"metadata_key": "年份", "metadata_value": "2021"}
    )
    assert [item["name"] for item in by_year.json()["items"]] == [
        "给水泵检修",
        "给水泵运行规程",
    ]

    both = client.get(
        _base(project_id),
        params={"name": "规程", "metadata_key": "来源", "metadata_value": "电厂"},
    )
    assert [item["name"] for item in both.json()["items"]] == [
        "锅炉运行规程",
        "给水泵运行规程",
    ]

    filename_only = client.get(_base(project_id), params={"name": "other"})
    assert filename_only.status_code == 200
    assert filename_only.json()["items"] == []
    assert filename_only.json()["total"] == 0


def test_search_stays_inside_the_project(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    _imported(client, power_plant, "给水泵运行规程", "a.txt", b"a", '{"年份": "2021"}')
    _imported(client, grid, "给水泵检修规程", "b.txt", b"b", '{"年份": "2021"}')

    found = client.get(
        _base(power_plant),
        params={"name": "给水泵", "metadata_key": "年份", "metadata_value": "2021"},
    )
    everything = client.get(_base(power_plant))

    assert [item["name"] for item in found.json()["items"]] == ["给水泵运行规程"]
    assert [item["name"] for item in everything.json()["items"]] == ["给水泵运行规程"]


def test_searching_a_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    response = client.get(f"/projects/{missing}/literature", params={"name": "规程"})

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"


def test_search_requires_every_metadata_condition(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "甲", "a.txt", b"a", '{"年份": "2021", "来源": "电厂"}')
    _imported(client, project_id, "乙", "b.txt", b"b", '{"年份": "2021", "来源": "电网"}')
    _imported(client, project_id, "丙", "c.txt", b"c", '{"年份": "2020", "来源": "电厂"}')

    found = client.get(
        _base(project_id),
        params=[
            ("metadata_key", "年份"),
            ("metadata_value", "2021"),
            ("metadata_key", "来源"),
            ("metadata_value", "电厂"),
        ],
    )

    assert found.status_code == 200
    assert [item["name"] for item in found.json()["items"]] == ["甲"]


def test_name_query_strips_ends_and_keeps_inner_space(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")
    time.sleep(0.002)  # 同上：隔开毫秒
    _imported(client, project_id, "给水 泵", "b.txt", b"b")

    stripped = client.get(_base(project_id), params={"name": "  给水泵  "})
    assert [item["name"] for item in stripped.json()["items"]] == ["给水泵运行规程"]

    inner = client.get(_base(project_id), params={"name": "给水 泵"})
    assert [item["name"] for item in inner.json()["items"]] == ["给水 泵"]

    blank = client.get(_base(project_id), params={"name": "   "})
    assert [item["name"] for item in blank.json()["items"]] == [
        "给水 泵",
        "给水泵运行规程",
    ]


def test_name_query_treats_like_wildcards_as_literal(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "100%负荷", "a.txt", b"a")
    _imported(client, project_id, "100负荷", "b.txt", b"b")
    _imported(client, project_id, "运_规程", "c.txt", b"c")
    _imported(client, project_id, r"路径\规程", "d.txt", b"d")

    percent = client.get(_base(project_id), params={"name": "%"})
    assert [item["name"] for item in percent.json()["items"]] == ["100%负荷"]

    underscore = client.get(_base(project_id), params={"name": "_"})
    assert [item["name"] for item in underscore.json()["items"]] == ["运_规程"]

    slash = client.get(_base(project_id), params={"name": "\\"})
    assert [item["name"] for item in slash.json()["items"]] == ["路径\\规程"]


def test_metadata_match_keeps_surrounding_space(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "甲", "a.txt", b"a", '{"年份": "2021 "}')
    _imported(client, project_id, "乙", "b.txt", b"b", '{"年份": "2021"}')

    exact = client.get(
        _base(project_id), params={"metadata_key": "年份", "metadata_value": "2021"}
    )
    assert [item["name"] for item in exact.json()["items"]] == ["乙"]

    spaced = client.get(
        _base(project_id),
        params={"metadata_key": "年份", "metadata_value": "2021 "},
    )
    assert [item["name"] for item in spaced.json()["items"]] == ["甲"]

    spaced_key = client.get(
        _base(project_id),
        params={"metadata_key": "年份 ", "metadata_value": "2021"},
    )
    assert spaced_key.json()["items"] == []


def test_search_matches_literature_that_has_a_metadata_key(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "甲", "a.txt", b"a", '{"密级": "内部", "年份": "2021"}')
    _imported(client, project_id, "乙", "b.txt", b"b", '{"年份": "2021"}')

    found = client.get(_base(project_id), params={"metadata_has": "密级"})

    assert found.status_code == 200
    assert [item["name"] for item in found.json()["items"]] == ["甲"]


def test_search_combines_name_and_every_metadata_condition(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(
        client, project_id, "给水泵运行规程", "a.txt", b"a",
        '{"年份": "2021", "来源": "电厂", "密级": "内部"}',
    )
    _imported(
        client, project_id, "给水泵检修", "b.txt", b"b",
        '{"年份": "2021", "来源": "电网", "密级": "内部"}',
    )
    _imported(
        client, project_id, "锅炉运行规程", "c.txt", b"c",
        '{"年份": "2021", "来源": "电厂", "密级": "内部"}',
    )
    _imported(
        client, project_id, "给水泵说明书", "d.txt", b"d", '{"年份": "2021", "来源": "电厂"}'
    )

    found = client.get(
        _base(project_id),
        params=[
            ("name", "给水泵"),
            ("metadata_key", "年份"),
            ("metadata_value", "2021"),
            ("metadata_key", "来源"),
            ("metadata_value", "电厂"),
            ("metadata_has", "密级"),
        ],
    )

    assert found.status_code == 200
    assert [item["name"] for item in found.json()["items"]] == ["给水泵运行规程"]


def test_unequal_metadata_key_and_value_counts_are_rejected(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")

    response = client.get(
        _base(project_id),
        params=[("metadata_key", "年份"), ("metadata_key", "来源"), ("metadata_value", "2021")],
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "metadata key and value must both be set"


def test_blank_metadata_query_lists_everything(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")
    listed = client.get(
        _base(project_id), params={"metadata_key": "  ", "metadata_value": " "}
    )
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()["items"]] == ["给水泵运行规程"]


def test_half_metadata_query_is_rejected(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")

    only_key = client.get(_base(project_id), params={"metadata_key": "年份"})
    only_value = client.get(_base(project_id), params={"metadata_value": "2021"})
    blank_value = client.get(
        _base(project_id), params={"metadata_key": "年份", "metadata_value": "   "}
    )
    empty_key = client.get(
        _base(project_id), params={"metadata_key": "", "metadata_value": "电厂"}
    )

    for response in (only_key, only_value, blank_value, empty_key):
        assert response.status_code == 422
        assert response.json()["detail"] == "metadata key and value must both be set"


def test_search_with_no_match_is_an_empty_list(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")
    found = client.get(_base(project_id), params={"name": "锅炉"})
    assert found.status_code == 200
    assert found.json()["items"] == []


def test_search_is_paginated(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    created = []
    for index in range(25):
        created.append(
            _imported(client, project_id, f"翻页规程{index}", "a.txt", b"a")["id"]
        )
        time.sleep(0.002)  # 隔开毫秒，id 顺序就是导入顺序

    first = client.get(_base(project_id))
    second = client.get(_base(project_id), params={"page": 2})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["total"] == 25
    assert len(first.json()["items"]) == 20
    assert len(second.json()["items"]) == 5
    paged = [item["id"] for item in first.json()["items"] + second.json()["items"]]
    assert paged == list(reversed(created))


def test_search_total_counts_only_the_matches(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a", '{"年份": "2021"}')
    _imported(client, project_id, "锅炉运行规程", "b.txt", b"b", '{"年份": "2020"}')

    found = client.get(
        _base(project_id), params={"metadata_key": "年份", "metadata_value": "2021"}
    )

    assert found.status_code == 200
    assert found.json()["total"] == 1
    assert [item["name"] for item in found.json()["items"]] == ["给水泵运行规程"]


def test_search_page_beyond_the_end_is_empty(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")

    listed = client.get(_base(project_id), params={"page": 2})

    assert listed.status_code == 200
    assert listed.json()["items"] == []
    assert listed.json()["total"] == 1


def test_search_rejects_invalid_pagination(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    _imported(client, project_id, "给水泵运行规程", "a.txt", b"a")

    for params in ({"page": 0}, {"page_size": 0}, {"page_size": 101}):
        rejected = client.get(_base(project_id), params=params)
        assert rejected.status_code == 422

    assert (
        client.get(_base(project_id), params={"page": 0}).json()["detail"]
        == "page must be at least 1"
    )
    assert (
        client.get(_base(project_id), params={"page_size": 101}).json()["detail"]
        == "page_size must be between 1 and 100"
    )


def test_download_returns_the_imported_original(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "pump.txt", b"pump text")

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert response.status_code == 200
    assert response.content == b"pump text"
    assert response.headers["content-type"] == "text/plain"
    assert response.headers["content-length"] == "9"
    assert response.headers["content-disposition"] == 'attachment; filename="pump.txt"'


def test_download_passes_a_chinese_file_name_as_filename_star(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(
        client, project_id, "给水泵运行规程", "给水泵运行规程.pdf", b"%PDF-1.4 pump"
    )

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert response.headers["content-type"] == "application/pdf"
    # 文件名里 7 个汉字各换成 1 个下划线。
    assert response.headers["content-disposition"] == (
        'attachment; filename="_______.pdf"; '
        "filename*=UTF-8''%E7%BB%99%E6%B0%B4%E6%B3%B5%E8%BF%90%E8%A1%8C%E8%A7%84%E7%A8%8B.pdf"
    )


@pytest.mark.parametrize("filename", ["锅炉/规程.txt", "锅炉\\规程.txt"])
def test_download_names_the_file_by_its_last_path_segment(
    client: TestClient, filename: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "规程", filename, b"pump text")

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert response.headers["content-disposition"] == (
        "attachment; filename=\"__.txt\"; filename*=UTF-8''%E8%A7%84%E7%A8%8B.txt"
    )


@pytest.mark.parametrize("filename", ["给水泵运行规程.pdf", "résumé.md", "annual 报告.pdf"])
def test_download_file_name_decodes_back_to_the_imported_one(
    client: TestClient, filename: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "规程", filename, b"pump text")

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    # 认 filename* 的客户端拿回原名，只认 filename 的客户端拿到全 ASCII 字符的退路。
    disposition = Message()
    disposition["Content-Disposition"] = response.headers["content-disposition"]
    extended = [
        value
        for name, value in disposition.get_params(failobj=[], header="content-disposition")
        if name == "filename" and isinstance(value, tuple)
    ]
    assert collapse_rfc2231_value(extended[0]) == filename
    plain = disposition.get_filename()
    assert plain is not None
    assert plain.isascii()


@pytest.mark.parametrize(
    ("filename", "fallback", "encoded"),
    [
        ('a"b.txt', "a_b.txt", "a%22b.txt"),
        ("a\x01b.txt", "a_b.txt", "a%01b.txt"),
    ],
)
def test_download_keeps_the_header_well_formed_for_an_unsafe_file_name(
    client: TestClient, filename: str, fallback: str, encoded: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported_with_verbatim_file_name(client, project_id, filename)

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert response.headers["content-disposition"] == (
        f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{encoded}'
    )


def test_download_keeps_the_file_name_recorded_at_import(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(
        client, project_id, "给水泵运行规程", "pump.txt", b"pump text", '{"年份": "2021"}'
    )
    renamed = client.patch(
        f"/projects/{project_id}/literature/{imported['id']}", json={"name": "锅炉运行规程"}
    )
    assert renamed.status_code == 200

    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert response.headers["content-disposition"] == 'attachment; filename="pump.txt"'


def test_download_leaves_the_literature_unchanged(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(
        client, project_id, "给水泵运行规程", "pump.txt", b"pump text", '{"年份": "2021"}'
    )
    base = f"/projects/{project_id}/literature/{imported['id']}"
    before = client.get(base).json()

    response = client.get(f"{base}/original")

    assert response.status_code == 200
    assert client.get(base).json() == before


def test_download_gives_same_named_literature_their_own_originals(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    first = _imported(client, project_id, "锅炉运行规程", "a.txt", b"first body")
    second = _imported(client, project_id, "锅炉运行规程", "锅炉运行规程.md", b"second body")

    downloaded = [
        client.get(f"/projects/{project_id}/literature/{item['id']}/original")
        for item in (first, second)
    ]

    assert [
        (response.content, response.headers["content-type"]) for response in downloaded
    ] == [(b"first body", "text/plain"), (b"second body", "text/markdown")]
    assert [response.headers["content-disposition"] for response in downloaded] == [
        'attachment; filename="a.txt"',
        "attachment; filename=\"______.md\"; "
        "filename*=UTF-8''%E9%94%85%E7%82%89%E8%BF%90%E8%A1%8C%E8%A7%84%E7%A8%8B.md",
    ]


def test_download_of_another_projects_literature_is_not_found(client: TestClient) -> None:
    power_plant = _project(client, "电厂规程问答")
    grid = _project(client, "电网检修记录")
    grid_literature = _imported(client, grid, "线路巡视记录", "b.txt", b"b")
    base = f"/projects/{power_plant}/literature/{grid_literature['id']}"

    response = client.get(f"{base}/original")

    assert response.status_code == 404
    literature = client.get(base)
    assert literature.status_code == 404
    assert response.json()["detail"] == literature.json()["detail"] == (
        f"literature {grid_literature['id']} was not found"
    )
    own = client.get(f"/projects/{grid}/literature/{grid_literature['id']}/original")
    assert (own.status_code, own.content) == (200, b"b")


def test_download_of_a_deleted_literature_is_not_found(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "pump.txt", b"pump text")

    deleted = client.delete(f"/projects/{project_id}/literature/{imported['id']}")
    response = client.get(f"/projects/{project_id}/literature/{imported['id']}/original")

    assert deleted.status_code == 204
    assert response.status_code == 404
    assert response.json()["detail"] == f"literature {imported['id']} was not found"


def test_download_from_a_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"

    response = client.get(f"/projects/{missing}/literature/{missing}/original")

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"


def test_download_with_a_non_uuid_id_is_rejected(client: TestClient) -> None:
    project_id = _project(client, "电厂规程问答")

    responses = [
        client.get(
            "/projects/not-a-uuid/literature/00000000-0000-7000-8000-000000000002/original"
        ),
        client.get(f"/projects/{project_id}/literature/not-a-uuid/original"),
    ]

    for response in responses:
        assert response.status_code == 422
        assert isinstance(response.json()["detail"], list)


def test_download_with_a_missing_original_object_is_a_server_error(
    client: TestClient, storage_root: Path, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "pump.txt", b"pump text")
    (storage_root / str(imported["original_id"])).unlink()
    url = f"/projects/{project_id}/literature/{imported['id']}/original"

    # 同一个请求发两遍：会抛异常的 client 上抛的就是原件不存在的错误，500 只能来自它。
    with pytest.raises(ObjectNotFound):
        client.get(url)
    response = _plain_client(database_url, LocalObjectStore(storage_root)).get(url)

    assert response.status_code == 500


def test_download_with_a_missing_original_record_is_a_server_error(
    client: TestClient, storage_root: Path, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    imported = _imported(client, project_id, "给水泵运行规程", "pump.txt", b"pump text")
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(
            "DELETE FROM file.stored_object WHERE id = %(id)s",
            {"id": UUID(str(imported["original_id"]))},
        )
    url = f"/projects/{project_id}/literature/{imported['id']}/original"

    # 同一个请求发两遍：会抛异常的 client 上抛的就是原件记录不存在的错误，500 只能来自它。
    with pytest.raises(ObjectNotFound):
        client.get(url)
    response = _plain_client(database_url, LocalObjectStore(storage_root)).get(url)

    assert response.status_code == 500


def test_download_reads_the_original_in_chunks_and_closes_it_afterwards(
    client: TestClient, storage_root: Path, database_url: str
) -> None:
    project_id = _project(client, "电厂规程问答")
    # 1 MiB，中间只有一个换行：按行读的话一次就会读到半份。
    body = bytes(512 * 1024) + b"\n" + bytes(512 * 1024 - 1)
    imported = _imported(client, project_id, "给水泵运行规程", "a.txt", body)
    spy = _SpyStore(LocalObjectStore(storage_root))

    response = _plain_client(database_url, spy).get(
        f"/projects/{project_id}/literature/{imported['id']}/original"
    )

    assert (response.status_code, response.content) == (200, body)
    (stream,) = spy.opened
    assert len(stream.reads) > 1
    assert 0 < max(stream.reads) <= 256 * 1024
    assert stream.closed


def _project(client: TestClient, name: str) -> str:
    created = client.post("/projects", json={"name": name})
    assert created.status_code == 201
    return created.json()["id"]


def _base(project_id: str) -> str:
    return f"/projects/{project_id}/literature"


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


def _imported_with_verbatim_file_name(
    client: TestClient, project_id: str, filename: str
) -> dict[str, object]:
    """自己拼 multipart 请求体，让文件名原样存下来，照 curl 和浏览器的做法。

    测试客户端会把引号转成 %22、把控制字符转成 %XX，存不下这样的文件名。
    """
    boundary = "original-boundary"
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="name"\r\n\r\n'
        "规程\r\n"
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="original"; filename="{filename}"\r\n'
        "Content-Type: text/plain\r\n\r\n"
        "pump text\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    response = client.post(
        f"/projects/{project_id}/literature",
        content=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    assert response.status_code == 201
    return response.json()


def _plain_client(database_url: str, store: ObjectStore) -> TestClient:
    """不把服务端的异常直接抛出来的客户端。断言 500 要用它，夹具 client 会把异常抛出来。"""
    return TestClient(create_app(database_url, store), raise_server_exceptions=False)


class _SpyStream(io.RawIOBase):
    """包住真实的流，记下每次 read 要了多少字节。只让按块 read：按行迭代对文件来说不是分块。"""

    def __init__(self, stream: BinaryIO) -> None:
        super().__init__()
        self._stream = stream
        self.reads: list[int] = []

    def readable(self) -> bool:
        return True

    def read(self, size: int = -1, /) -> bytes:
        self.reads.append(size)
        return self._stream.read(size)

    def readline(self, size: int = -1, /) -> bytes:
        raise io.UnsupportedOperation("取原件要按块 read，不能按行迭代")

    def close(self) -> None:
        self._stream.close()
        super().close()


class _SpyStore:
    """包住真实的对象存储，记下接口从 open 这个端口拿到的流。"""

    def __init__(self, store: ObjectStore) -> None:
        self._store = store
        self.opened: list[_SpyStream] = []

    def put(self, storage_key: str, body: bytes) -> None:
        self._store.put(storage_key, body)

    def get(self, storage_key: str) -> bytes:
        return self._store.get(storage_key)

    def open(self, storage_key: str) -> BinaryIO:
        stream = _SpyStream(self._store.open(storage_key))
        self.opened.append(stream)
        return cast(BinaryIO, stream)

    def delete(self, storage_key: str) -> None:
        self._store.delete(storage_key)


def _stored_originals(database_url: str) -> int:
    with psycopg.connect(database_url, autocommit=True) as connection:
        remaining = connection.execute("SELECT count(*) FROM file.stored_object").fetchone()
    assert remaining is not None
    return remaining[0]
