import time
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

_PAYLOAD = {
    "name": "本地模型",
    "base_url": "http://localhost:11434/v1",
    "api_key": "sk-first",
    "model_name": "qwen2.5",
}


def _create_project(client: TestClient, name: str = "电厂规程问答") -> str:
    response = client.post("/projects", json={"name": name})
    assert response.status_code == 201
    project_id: str = response.json()["id"]
    return project_id


def _create_model(
    client: TestClient, project_id: str, **overrides: str
) -> dict[str, object]:
    response = client.post(
        f"/projects/{project_id}/models", json={**_PAYLOAD, **overrides}
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


def test_create_lists_models_without_the_key_and_selects_the_first(
    client: TestClient,
) -> None:
    project_id = _create_project(client)
    first = _create_model(client, project_id)
    time.sleep(0.002)  # uuid7 的时间戳是毫秒级，隔开保证后建的 id 一定更大
    second = _create_model(client, project_id, name="远端模型", model_name="gpt-4o")

    assert "api_key" not in first
    assert first["project_id"] == project_id
    listed = client.get(f"/projects/{project_id}/models")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [first["id"], second["id"]]

    project = client.get(f"/projects/{project_id}").json()
    assert project["selected_model_id"] == first["id"]


def test_update_keeps_the_key_when_it_stays_blank(client: TestClient, database_url: str) -> None:
    project_id = _create_project(client)
    model = _create_model(client, project_id)

    updated = client.patch(
        f"/projects/{project_id}/models/{model['id']}",
        json={"name": "改了名字", "api_key": ""},
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "改了名字"
    assert "api_key" not in updated.json()
    with psycopg.connect(database_url, autocommit=True) as connection:
        key = connection.execute(
            "SELECT api_key FROM project.model WHERE id = %s", (model["id"],)
        ).fetchone()
        changed = client.patch(
            f"/projects/{project_id}/models/{model['id']}",
            json={"api_key": "sk-second"},
        )
        assert changed.status_code == 200, changed.text
        after = connection.execute(
            "SELECT api_key FROM project.model WHERE id = %s", (model["id"],)
        ).fetchone()

    assert key == ("sk-first",)
    assert after == ("sk-second",)


def test_deleting_the_selected_model_clears_the_selection(client: TestClient) -> None:
    project_id = _create_project(client)
    first = _create_model(client, project_id)
    second = _create_model(client, project_id, name="远端模型")

    deleted = client.delete(f"/projects/{project_id}/models/{first['id']}")

    assert deleted.status_code == 204
    assert client.get(f"/projects/{project_id}").json()["selected_model_id"] is None

    other = client.delete(f"/projects/{project_id}/models/{second['id']}")
    assert other.status_code == 204
    assert client.get(f"/projects/{project_id}").json()["selected_model_id"] is None


def test_deleting_a_model_that_is_not_selected_keeps_the_selection(
    client: TestClient,
) -> None:
    project_id = _create_project(client)
    selected = _create_model(client, project_id)
    other = _create_model(client, project_id, name="远端模型")

    deleted = client.delete(f"/projects/{project_id}/models/{other['id']}")

    assert deleted.status_code == 204
    assert (
        client.get(f"/projects/{project_id}").json()["selected_model_id"]
        == selected["id"]
    )


def test_select_a_model_changes_the_project(client: TestClient) -> None:
    project_id = _create_project(client)
    first = _create_model(client, project_id)
    second = _create_model(client, project_id, name="远端模型")

    selected = client.put(
        f"/projects/{project_id}/selected-model", json={"model_id": second["id"]}
    )

    assert selected.status_code == 200, selected.text
    assert selected.json()["selected_model_id"] == second["id"]
    assert (
        client.get(f"/projects/{project_id}").json()["selected_model_id"]
        == second["id"]
    )
    assert first["id"] != second["id"]


def test_a_model_from_another_project_is_not_found(client: TestClient) -> None:
    owner = _create_project(client)
    other = _create_project(client, "电网检修记录")
    model = _create_model(client, owner)

    selected = client.put(
        f"/projects/{other}/selected-model", json={"model_id": model["id"]}
    )
    patched = client.patch(
        f"/projects/{other}/models/{model['id']}", json={"name": "改名"}
    )
    deleted = client.delete(f"/projects/{other}/models/{model['id']}")

    assert selected.status_code == 404
    assert selected.json()["detail"] == f"model {model['id']} was not found"
    assert patched.status_code == 404
    assert patched.json()["detail"] == f"model {model['id']} was not found"
    assert deleted.status_code == 404


def test_a_missing_project_is_not_found_before_validation(client: TestClient) -> None:
    missing = str(uuid4())

    created = client.post(
        f"/projects/{missing}/models", json={**_PAYLOAD, "name": "   "}
    )
    listed = client.get(f"/projects/{missing}/models")
    selected = client.put(f"/projects/{missing}/selected-model", json={"model_id": missing})

    assert created.status_code == 404
    assert created.json()["detail"] == f"project {missing} was not found"
    assert listed.status_code == 404
    assert selected.status_code == 404


def test_rejects_blank_model_fields(client: TestClient) -> None:
    project_id = _create_project(client)

    for field in ("name", "base_url", "api_key", "model_name"):
        rejected = client.post(
            f"/projects/{project_id}/models", json={**_PAYLOAD, field: "   "}
        )
        assert rejected.status_code == 422, field
        assert rejected.json()["detail"] == f"{field} is required"

    model = _create_model(client, project_id)
    for field in ("name", "base_url", "model_name"):
        rejected = client.patch(
            f"/projects/{project_id}/models/{model['id']}", json={field: "  "}
        )
        assert rejected.status_code == 422, field
        assert rejected.json()["detail"] == f"{field} is required"


def test_missing_model_id_is_not_found(client: TestClient) -> None:
    project_id = _create_project(client)
    missing = str(uuid4())

    patched = client.patch(f"/projects/{project_id}/models/{missing}", json={})
    deleted = client.delete(f"/projects/{project_id}/models/{missing}")
    selected = client.put(
        f"/projects/{project_id}/selected-model", json={"model_id": missing}
    )

    assert patched.status_code == 404
    assert patched.json()["detail"] == f"model {missing} was not found"
    assert deleted.status_code == 404
    assert selected.status_code == 404


def test_model_list_of_an_empty_project_is_empty(client: TestClient) -> None:
    project_id = _create_project(client)

    listed = client.get(f"/projects/{project_id}/models")

    assert listed.status_code == 200
    assert listed.json() == []
