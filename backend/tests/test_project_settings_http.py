from uuid import uuid4

from fastapi.testclient import TestClient


def _create_project(client: TestClient) -> str:
    response = client.post("/projects", json={"name": "电厂规程问答"})
    assert response.status_code == 201
    project_id: str = response.json()["id"]
    return project_id


def test_default_settings_come_from_the_code(client: TestClient) -> None:
    project_id = _create_project(client)

    settings = client.get(f"/projects/{project_id}/settings")

    assert settings.status_code == 200
    body = settings.json()
    assert body["question_prompt_customized"] is False
    assert body["question_language"] == "source"
    assert "{{text}}" in body["question_prompt"]
    assert "{{count}}" in body["question_prompt"]


def test_patch_changes_the_prompt_and_the_language(client: TestClient) -> None:
    project_id = _create_project(client)
    prompt = "请根据下面的文本生成 {{count}} 个问题。\n{{text}}"

    patched = client.patch(
        f"/projects/{project_id}/settings",
        json={"question_prompt": prompt, "question_language": "en"},
    )

    assert patched.status_code == 200, patched.text
    assert patched.json()["question_prompt"] == prompt
    assert patched.json()["question_prompt_customized"] is True
    assert patched.json()["question_language"] == "en"
    assert client.get(f"/projects/{project_id}/settings").json() == patched.json()


def test_patch_language_only_keeps_the_prompt(client: TestClient) -> None:
    project_id = _create_project(client)
    prompt = "生成 {{count}} 个问题。\n{{text}}"
    client.patch(f"/projects/{project_id}/settings", json={"question_prompt": prompt})

    patched = client.patch(
        f"/projects/{project_id}/settings", json={"question_language": "zh"}
    )

    assert patched.json()["question_prompt"] == prompt
    assert patched.json()["question_prompt_customized"] is True
    assert patched.json()["question_language"] == "zh"


def test_reset_restores_the_default_prompt_and_keeps_the_language(
    client: TestClient,
) -> None:
    project_id = _create_project(client)
    default = client.get(f"/projects/{project_id}/settings").json()
    client.patch(
        f"/projects/{project_id}/settings",
        json={"question_prompt": "自定义 {{count}} {{text}}", "question_language": "en"},
    )

    reset = client.delete(f"/projects/{project_id}/settings/question-prompt")

    assert reset.status_code == 204
    body = client.get(f"/projects/{project_id}/settings").json()
    assert body["question_prompt"] == default["question_prompt"]
    assert body["question_prompt_customized"] is False
    assert body["question_language"] == "en"


def test_reset_without_a_custom_prompt_is_fine(client: TestClient) -> None:
    project_id = _create_project(client)

    reset = client.delete(f"/projects/{project_id}/settings/question-prompt")

    assert reset.status_code == 204


def test_rejects_a_prompt_without_both_placeholders(client: TestClient) -> None:
    project_id = _create_project(client)

    for prompt in ("只有 {{text}}", "只有 {{count}}", "两个都没有", ""):
        rejected = client.patch(
            f"/projects/{project_id}/settings", json={"question_prompt": prompt}
        )
        assert rejected.status_code == 422, prompt
        assert (
            rejected.json()["detail"]
            == "question prompt must contain {{text}} and {{count}}"
        )


def test_rejects_an_unknown_language(client: TestClient) -> None:
    project_id = _create_project(client)

    for language in ("fr", "zh-CN", "", "source "):
        rejected = client.patch(
            f"/projects/{project_id}/settings", json={"question_language": language}
        )
        assert rejected.status_code == 422, language
        assert rejected.json()["detail"] == "question_language must be source, zh or en"


def test_rejects_null_fields_and_extra_keys(client: TestClient) -> None:
    project_id = _create_project(client)

    null_prompt = client.patch(
        f"/projects/{project_id}/settings", json={"question_prompt": None}
    )
    null_language = client.patch(
        f"/projects/{project_id}/settings", json={"question_language": None}
    )
    extra = client.patch(
        f"/projects/{project_id}/settings", json={"question_prompt": "{{text}} {{count}}", "x": 1}
    )

    assert null_prompt.status_code == 422
    assert null_prompt.json()["detail"] == "question prompt must contain {{text}} and {{count}}"
    assert null_language.status_code == 422
    assert null_language.json()["detail"] == "question_language must be source, zh or en"
    assert extra.status_code == 422
    assert isinstance(extra.json()["detail"], list)


def test_settings_of_a_missing_project_are_not_found(client: TestClient) -> None:
    missing = str(uuid4())

    fetched = client.get(f"/projects/{missing}/settings")
    patched = client.patch(f"/projects/{missing}/settings", json={"question_language": "en"})
    reset = client.delete(f"/projects/{missing}/settings/question-prompt")

    assert fetched.status_code == 404
    assert fetched.json()["detail"] == f"project {missing} was not found"
    assert patched.status_code == 404
    assert reset.status_code == 404
