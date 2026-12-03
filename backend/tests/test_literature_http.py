from uuid import UUID

import psycopg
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


def test_delete_leaves_no_metadata_rows_behind(client: TestClient, database_url: str) -> None:
    created = _post(client, "规程", "a.txt", b"x", '{"年份": "2021"}').json()
    literature_id = created["id"]
    assert isinstance(literature_id, str)

    assert client.delete(f"/literature/{literature_id}").status_code == 204

    with psycopg.connect(database_url, autocommit=True) as connection:
        remaining = connection.execute(
            """
            SELECT count(*) FROM metadata.entry
            WHERE owner_type = 'literature' AND owner_id = %(id)s
            """,
            {"id": UUID(literature_id)},
        ).fetchone()
    assert remaining == (0,)


def test_missing_literature_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"
    assert client.get(f"/literature/{missing}").status_code == 404
    assert client.delete(f"/literature/{missing}").status_code == 404
    assert client.patch(f"/literature/{missing}", json={"name": "规程"}).status_code == 404


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_search_matches_name_substring_and_exact_metadata(client: TestClient) -> None:
    pump = _post(
        client,
        "给水泵运行规程",
        "other.pdf",
        b"pump",
        '{"年份": "2021", "来源": "电厂"}',
    )
    repair = _post(client, "给水泵检修", "给水泵运行规程.pdf", b"repair", '{"年份": "2021"}')
    boiler = _post(
        client,
        "锅炉运行规程",
        "boiler.txt",
        b"boiler",
        '{"来源": "电厂", "年份": "2020"}',
    )
    assert pump.status_code == 201
    assert repair.status_code == 201
    assert boiler.status_code == 201

    by_name = client.get("/literature", params={"name": "给水泵"})
    assert by_name.status_code == 200
    assert [item["name"] for item in by_name.json()] == ["给水泵检修", "给水泵运行规程"]

    by_year = client.get(
        "/literature",
        params={"metadata_key": "年份", "metadata_value": "2021"},
    )
    assert [item["name"] for item in by_year.json()] == ["给水泵检修", "给水泵运行规程"]

    both = client.get(
        "/literature",
        params={"name": "规程", "metadata_key": "来源", "metadata_value": "电厂"},
    )
    assert [item["name"] for item in both.json()] == ["锅炉运行规程", "给水泵运行规程"]

    filename_only = client.get("/literature", params={"name": "other"})
    assert filename_only.status_code == 200
    assert filename_only.json() == []


def test_search_requires_every_metadata_condition(client: TestClient) -> None:
    both = _post(client, "甲", "a.txt", b"a", '{"年份": "2021", "来源": "电厂"}')
    year_only = _post(client, "乙", "b.txt", b"b", '{"年份": "2021", "来源": "电网"}')
    source_only = _post(client, "丙", "c.txt", b"c", '{"年份": "2020", "来源": "电厂"}')
    assert both.status_code == 201
    assert year_only.status_code == 201
    assert source_only.status_code == 201

    found = client.get(
        "/literature",
        params=[
            ("metadata_key", "年份"),
            ("metadata_value", "2021"),
            ("metadata_key", "来源"),
            ("metadata_value", "电厂"),
        ],
    )

    assert found.status_code == 200
    assert [item["name"] for item in found.json()] == ["甲"]


def test_name_query_strips_ends_and_keeps_inner_space(client: TestClient) -> None:
    _ingest(client, "给水泵运行规程", "a.txt", b"a")
    _ingest(client, "给水 泵", "b.txt", b"b")

    stripped = client.get("/literature", params={"name": "  给水泵  "})
    assert [item["name"] for item in stripped.json()] == ["给水泵运行规程"]

    inner = client.get("/literature", params={"name": "给水 泵"})
    assert [item["name"] for item in inner.json()] == ["给水 泵"]

    blank = client.get("/literature", params={"name": "   "})
    assert [item["name"] for item in blank.json()] == ["给水 泵", "给水泵运行规程"]


def test_name_query_treats_like_wildcards_as_literal(client: TestClient) -> None:
    _ingest(client, "100%负荷", "a.txt", b"a")
    _ingest(client, "100负荷", "b.txt", b"b")
    _ingest(client, "运_规程", "c.txt", b"c")
    _ingest(client, r"路径\规程", "d.txt", b"d")

    percent = client.get("/literature", params={"name": "%"})
    assert [item["name"] for item in percent.json()] == ["100%负荷"]

    underscore = client.get("/literature", params={"name": "_"})
    assert [item["name"] for item in underscore.json()] == ["运_规程"]

    slash = client.get("/literature", params={"name": "\\"})
    assert [item["name"] for item in slash.json()] == ["路径\\规程"]


def test_metadata_match_keeps_surrounding_space(client: TestClient) -> None:
    _post(client, "甲", "a.txt", b"a", '{"年份": "2021 "}')
    _post(client, "乙", "b.txt", b"b", '{"年份": "2021"}')

    exact = client.get("/literature", params={"metadata_key": "年份", "metadata_value": "2021"})
    assert [item["name"] for item in exact.json()] == ["乙"]

    spaced = client.get(
        "/literature",
        params={"metadata_key": "年份", "metadata_value": "2021 "},
    )
    assert [item["name"] for item in spaced.json()] == ["甲"]

    spaced_key = client.get(
        "/literature",
        params={"metadata_key": "年份 ", "metadata_value": "2021"},
    )
    assert spaced_key.json() == []


def test_search_matches_literature_that_has_a_metadata_key(client: TestClient) -> None:
    secret = _post(client, "甲", "a.txt", b"a", '{"密级": "内部", "年份": "2021"}')
    public = _post(client, "乙", "b.txt", b"b", '{"年份": "2021"}')
    assert secret.status_code == 201
    assert public.status_code == 201

    found = client.get("/literature", params={"metadata_has": "密级"})

    assert found.status_code == 200
    assert [item["name"] for item in found.json()] == ["甲"]


def test_search_combines_name_and_every_metadata_condition(client: TestClient) -> None:
    wanted = _post(
        client, "给水泵运行规程", "a.txt", b"a", '{"年份": "2021", "来源": "电厂", "密级": "内部"}'
    )
    other_source = _post(
        client, "给水泵检修", "b.txt", b"b", '{"年份": "2021", "来源": "电网", "密级": "内部"}'
    )
    other_name = _post(
        client, "锅炉运行规程", "c.txt", b"c", '{"年份": "2021", "来源": "电厂", "密级": "内部"}'
    )
    without_key = _post(
        client, "给水泵说明书", "d.txt", b"d", '{"年份": "2021", "来源": "电厂"}'
    )
    assert wanted.status_code == 201
    assert other_source.status_code == 201
    assert other_name.status_code == 201
    assert without_key.status_code == 201

    found = client.get(
        "/literature",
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
    assert [item["name"] for item in found.json()] == ["给水泵运行规程"]


def test_unequal_metadata_key_and_value_counts_are_rejected(client: TestClient) -> None:
    _ingest(client, "给水泵运行规程", "a.txt", b"a")

    response = client.get(
        "/literature",
        params=[("metadata_key", "年份"), ("metadata_key", "来源"), ("metadata_value", "2021")],
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "metadata key and value must both be set"
    assert [item["name"] for item in client.get("/literature").json()] == ["给水泵运行规程"]


def test_blank_metadata_query_lists_everything(client: TestClient) -> None:
    _ingest(client, "给水泵运行规程", "a.txt", b"a")
    listed = client.get(
        "/literature",
        params={"metadata_key": "  ", "metadata_value": " "},
    )
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["给水泵运行规程"]


def test_half_metadata_query_is_rejected(client: TestClient) -> None:
    _ingest(client, "给水泵运行规程", "a.txt", b"a")

    only_key = client.get("/literature", params={"metadata_key": "年份"})
    only_value = client.get("/literature", params={"metadata_value": "2021"})
    blank_value = client.get(
        "/literature",
        params={"metadata_key": "年份", "metadata_value": "   "},
    )
    empty_key = client.get(
        "/literature",
        params={"metadata_key": "", "metadata_value": "电厂"},
    )

    for response in (only_key, only_value, blank_value, empty_key):
        assert response.status_code == 422
        assert response.json()["detail"] == "metadata key and value must both be set"
    assert [item["name"] for item in client.get("/literature").json()] == ["给水泵运行规程"]


def test_search_with_no_match_is_an_empty_list(client: TestClient) -> None:
    _ingest(client, "给水泵运行规程", "a.txt", b"a")
    found = client.get("/literature", params={"name": "锅炉"})
    assert found.status_code == 200
    assert found.json() == []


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
