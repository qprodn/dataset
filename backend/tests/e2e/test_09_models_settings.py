"""模型配置和项目设置：增删改查、选中模型、密钥不回显、设置的保存和恢复默认。

这一组不调模型：只验证配置的读写和约束，不会往任何模型端点发请求。
"""

from typing import Any

from .client import describe
from .storage import Storage
from .workspace import Case, Workspace


def _no_key(model: dict[str, Any]) -> None:
    assert "api_key" not in model, model


def test_model_crud_keeps_the_key_private_and_deleting_the_selected_model_clears_it(
    case: Case, workspace: Workspace
) -> None:
    first = case.model(name=case.name("model-first"))
    second = case.model(
        name=case.name("model-second"), model_name="e2e-model-second"
    )

    _no_key(first)
    _no_key(second)
    assert first["project_id"] == workspace.project_id
    assert first["name"] == case.name("model-first")
    assert first["base_url"] == "http://127.0.0.1:9/v1"
    assert first["model_name"] == "e2e-model"
    assert first["created_at"] == first["updated_at"]

    listed = workspace.models()
    our_ids = [first["id"], second["id"]]
    assert [item["id"] for item in listed if item["id"] in our_ids] == our_ids
    for item in listed:
        _no_key(item)

    patched = workspace.api.patch(
        workspace.model_path(first["id"]),
        json={
            "name": case.name("model-renamed"),
            "base_url": "http://127.0.0.1:10/v1",
            "model_name": "e2e-model-renamed",
            "api_key": "",
        },
    )
    workspace.api.expect(patched, 200)
    body = patched.json()
    _no_key(body)
    assert body["name"] == case.name("model-renamed")
    assert body["base_url"] == "http://127.0.0.1:10/v1"
    assert body["model_name"] == "e2e-model-renamed"

    selected = workspace.api.put(
        workspace.selected_model_path, json={"model_id": second["id"]}
    )
    workspace.api.expect(selected, 200)
    assert selected.json()["selected_model_id"] == second["id"]
    assert (
        workspace.api.expect(
            workspace.api.get(f"/projects/{workspace.project_id}"), 200
        ).json()["selected_model_id"]
        == second["id"]
    )

    deleted = workspace.api.delete(workspace.model_path(second["id"]))
    workspace.api.expect(deleted, 204)
    project = workspace.api.expect(
        workspace.api.get(f"/projects/{workspace.project_id}"), 200
    ).json()
    assert project["selected_model_id"] is None

    deleted = workspace.api.delete(workspace.model_path(first["id"]))
    workspace.api.expect(deleted, 204)
    assert [item["id"] for item in workspace.models() if item["id"] in our_ids] == []

    missing = workspace.api.delete(workspace.model_path(first["id"]))
    assert missing.status_code == 404, describe(missing)
    assert missing.json() == {"detail": f"model {first['id']} was not found"}


def test_model_fields_are_validated_and_keys_are_never_returned(
    case: Case, workspace: Workspace
) -> None:
    created = case.create_model(name=case.name("model-validation"))
    model = workspace.api.expect(created, 201).json()

    blank = workspace.api.post(
        workspace.models_path,
        json={
            "name": "   ",
            "base_url": "http://127.0.0.1:9/v1",
            "api_key": "sk-e2e",
            "model_name": "e2e-model",
        },
    )
    assert blank.status_code == 422, describe(blank)
    assert blank.json() == {"detail": "name is required"}

    null_name = workspace.api.patch(
        workspace.model_path(model["id"]), json={"name": None}
    )
    assert null_name.status_code == 422, describe(null_name)
    assert null_name.json() == {"detail": "name is required"}

    foreign = workspace.api.put(
        workspace.selected_model_path,
        json={"model_id": "00000000-0000-7000-8000-000000000001"},
    )
    assert foreign.status_code == 404, describe(foreign)
    assert foreign.json() == {
        "detail": "model 00000000-0000-7000-8000-000000000001 was not found"
    }


def test_settings_are_saved_and_the_prompt_can_be_reset_to_the_default(
    workspace: Workspace, optional_storage: Storage | None
) -> None:
    # 上一次失败可能留下自定义设置；先回到默认，断言才有确定的起点。
    workspace.api.expect(
        workspace.api.delete(workspace.question_prompt_path), 204
    )
    workspace.api.expect(
        workspace.api.patch(workspace.settings_path, json={"question_language": "source"}),
        200,
    )
    default = workspace.settings()
    assert default["question_prompt_customized"] is False
    assert default["question_language"] == "source"
    assert "{{text}}" in default["question_prompt"]
    assert "{{count}}" in default["question_prompt"]

    prompt = "请根据下面的文本生成 {{count}} 个问题。\n{{text}}"
    patched = workspace.api.patch(
        workspace.settings_path,
        json={"question_prompt": prompt, "question_language": "en"},
    )
    workspace.api.expect(patched, 200)
    assert patched.json()["question_prompt"] == prompt
    assert patched.json()["question_prompt_customized"] is True
    assert patched.json()["question_language"] == "en"
    assert workspace.settings() == patched.json()

    missing_placeholder = workspace.api.patch(
        workspace.settings_path, json={"question_prompt": "只有 {{text}}"}
    )
    assert missing_placeholder.status_code == 422, describe(missing_placeholder)
    assert missing_placeholder.json() == {
        "detail": "question prompt must contain {{text}} and {{count}}"
    }

    bad_language = workspace.api.patch(
        workspace.settings_path, json={"question_language": "fr"}
    )
    assert bad_language.status_code == 422, describe(bad_language)
    assert bad_language.json() == {
        "detail": "question_language must be source, zh or en"
    }

    if optional_storage is not None:
        assert optional_storage.setting_value(workspace.project_id, "question_prompt") == prompt
        assert optional_storage.setting_value(workspace.project_id, "question_language") == "en"

    reset = workspace.api.delete(workspace.question_prompt_path)
    workspace.api.expect(reset, 204)
    after = workspace.settings()
    assert after["question_prompt"] == default["question_prompt"]
    assert after["question_prompt_customized"] is False
    assert after["question_language"] == "en"

    if optional_storage is not None:
        assert (
            optional_storage.setting_value(workspace.project_id, "question_prompt")
            is None
        )
        assert optional_storage.setting_value(workspace.project_id, "question_language") == "en"

    # 恢复语言，别把改动留给后面的用例。
    workspace.api.expect(
        workspace.api.patch(workspace.settings_path, json={"question_language": "source"}),
        200,
    )
