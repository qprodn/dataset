import pytest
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
    first = client.post("/projects", json={"name": "电厂规程问答"})
    second = client.post("/projects", json={"name": "电网检修记录"})

    listed = client.get("/projects")

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [
        second.json()["id"],
        first.json()["id"],
    ]
    assert [item["name"] for item in listed.json()] == ["电网检修记录", "电厂规程问答"]


def test_duplicate_names_are_separate_projects(client: TestClient) -> None:
    first = client.post("/projects", json={"name": "电厂规程问答"})
    second = client.post("/projects", json={"name": "电厂规程问答"})

    listed = client.get("/projects")
    assert [item["id"] for item in listed.json()] == [
        second.json()["id"],
        first.json()["id"],
    ]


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
    assert client.get("/projects").json() == []


def test_missing_project_is_not_found(client: TestClient) -> None:
    missing = "00000000-0000-7000-8000-000000000001"
    response = client.get(f"/projects/{missing}")

    assert response.status_code == 404
    assert response.json()["detail"] == f"project {missing} was not found"
