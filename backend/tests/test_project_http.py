import time

from fastapi.testclient import TestClient


def test_create_makes_the_project_retrievable(client: TestClient) -> None:
    created = client.post("/projects", json={"name": "电厂规程问答"})

    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "电厂规程问答"
    assert body["id"]

    detail = client.get(f"/projects/{body['id']}")
    assert detail.status_code == 200
    assert detail.json() == body


def test_list_shows_newest_first(client: TestClient) -> None:
    first = client.post("/projects", json={"name": "电厂规程问答"}).json()
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证后建的 id 一定更大
    second = client.post("/projects", json={"name": "电网检修记录"}).json()

    listed = client.get("/projects")

    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [item["id"] for item in items] == [second["id"], first["id"]]
    assert [item["name"] for item in items] == ["电网检修记录", "电厂规程问答"]
    assert listed.json()["total"] == 2
    assert listed.json()["page"] == 1
    assert listed.json()["page_size"] == 20


def test_duplicate_names_are_separate_projects(client: TestClient) -> None:
    first = client.post("/projects", json={"name": "电厂规程问答"}).json()
    time.sleep(0.002)  # 同上：隔开毫秒
    second = client.post("/projects", json={"name": "电厂规程问答"}).json()

    listed = client.get("/projects")
    assert [item["id"] for item in listed.json()["items"]] == [
        second["id"],
        first["id"],
    ]


def test_pages_through_all_projects(client: TestClient) -> None:
    created = []
    for index in range(25):
        created.append(
            client.post("/projects", json={"name": f"翻页项目{index}"}).json()["id"]
        )
        time.sleep(0.002)  # 隔开毫秒，id 顺序就是创建顺序

    first = client.get("/projects")
    second = client.get("/projects", params={"page": 2})

    assert first.status_code == 200
    assert second.status_code == 200
    assert len(first.json()["items"]) == 20
    assert len(second.json()["items"]) == 5
    assert first.json()["total"] == 25
    paged = [item["id"] for item in first.json()["items"] + second.json()["items"]]
    assert paged == list(reversed(created))


def test_page_size_can_be_set_between_1_and_100(client: TestClient) -> None:
    first = client.post("/projects", json={"name": "电厂规程问答"}).json()
    time.sleep(0.002)  # 同上：隔开毫秒
    second = client.post("/projects", json={"name": "电网检修记录"}).json()

    for page_size in (1, 100):
        listed = client.get("/projects", params={"page_size": page_size})
        assert listed.status_code == 200
        assert listed.json()["page_size"] == page_size

    one_per_page = client.get("/projects", params={"page": 2, "page_size": 1})
    assert [item["id"] for item in one_per_page.json()["items"]] == [first["id"]]
    everything = client.get("/projects", params={"page_size": 100})
    assert [item["id"] for item in everything.json()["items"]] == [
        second["id"],
        first["id"],
    ]


def test_page_beyond_the_end_is_empty(client: TestClient) -> None:
    client.post("/projects", json={"name": "电厂规程问答"})

    listed = client.get("/projects", params={"page": 2})

    assert listed.status_code == 200
    assert listed.json()["items"] == []
    assert listed.json()["total"] == 1
    assert listed.json()["page"] == 2


def test_rejects_invalid_pagination(client: TestClient) -> None:
    for params in ({"page": 0}, {"page": -1}, {"page_size": 0}, {"page_size": 101}):
        rejected = client.get("/projects", params=params)
        assert rejected.status_code == 422

    assert (
        client.get("/projects", params={"page": 0}).json()["detail"]
        == "page must be at least 1"
    )
    assert (
        client.get("/projects", params={"page_size": 101}).json()["detail"]
        == "page_size must be between 1 and 100"
    )

    framework = client.get("/projects", params={"page": "第一页"})
    assert framework.status_code == 422
    assert isinstance(framework.json()["detail"], list)


def test_create_strips_the_name(client: TestClient) -> None:
    created = client.post("/projects", json={"name": "  电厂规程问答  "})

    assert created.status_code == 201
    assert created.json()["name"] == "电厂规程问答"
    detail = client.get(f"/projects/{created.json()['id']}")
    assert detail.json()["name"] == "电厂规程问答"


def test_rejects_a_blank_name(client: TestClient) -> None:
    response = client.post("/projects", json={"name": "   "})

    assert response.status_code == 422
    assert response.json()["detail"] == "name is required"
    assert client.get("/projects").json()["items"] == []


def test_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"
    response = client.get(f"/projects/{missing}")

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"
