from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from dataset_backend.file.infrastructure import LocalObjectStore
from dataset_backend.llm.domain import (
    LlmClient,
    LlmClientFactory,
    LlmRejected,
    LlmTimeout,
    LlmUpstreamError,
)
from dataset_backend.llm.http import llm_http_error
from dataset_backend.llm.sdk import OpenAiLlmClientFactory
from dataset_backend.main import create_app
from dataset_backend.model.domain import ProjectModel

_MODEL = {
    "name": "本地模型",
    "base_url": "http://localhost:11434/v1",
    "api_key": "sk-only-in-config",
    "model_name": "qwen2.5",
}


class FakeClient:
    def __init__(self, results: list[str | Exception]) -> None:
        self.results = results
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeFactory:
    def __init__(self, client: FakeClient) -> None:
        self.client = client
        self.models: list[ProjectModel] = []

    def client_for(self, model: ProjectModel) -> LlmClient:
        self.models.append(model)
        return self.client


def _project_and_model(client: TestClient) -> tuple[str, str]:
    project_id = client.post("/projects", json={"name": "电厂规程问答"}).json()["id"]
    created = client.post(f"/projects/{project_id}/models", json=_MODEL)
    assert created.status_code == 201, created.text
    model_id: str = created.json()["id"]
    return project_id, model_id


def _app_with(
    database_url: str, storage_root: Path, factory: LlmClientFactory
) -> TestClient:
    return TestClient(
        create_app(database_url, LocalObjectStore(storage_root), factory)
    )


def test_connectivity_test_reports_success_and_latency(
    client: TestClient, database_url: str, tmp_path: Path
) -> None:
    project_id, model_id = _project_and_model(client)
    fake = FakeClient(["OK"])
    factory = FakeFactory(fake)

    with _app_with(database_url, tmp_path, factory) as app:
        tested = app.post(f"/projects/{project_id}/models/{model_id}/test")

    assert tested.status_code == 200, tested.text
    assert tested.json()["ok"] is True
    assert tested.json()["latency_ms"] > 0
    assert fake.prompts == ["Reply with exactly OK."]
    assert [model.id for model in factory.models] == [UUID(model_id)]
    assert factory.models[0].api_key == "sk-only-in-config"


def test_connectivity_test_reports_an_upstream_failure_without_leaking(
    client: TestClient, database_url: str, tmp_path: Path
) -> None:
    project_id, model_id = _project_and_model(client)
    fake = FakeClient([LlmRejected(401)])
    factory = FakeFactory(fake)

    with _app_with(database_url, tmp_path, factory) as app:
        tested = app.post(f"/projects/{project_id}/models/{model_id}/test")

    assert tested.status_code == 502
    detail = tested.json()["detail"]
    assert detail == "upstream model rejected the request (status 401)"
    assert "sk-only-in-config" not in detail
    assert "Reply with exactly OK." not in detail


def test_connectivity_timeout_is_also_502(
    client: TestClient, database_url: str, tmp_path: Path
) -> None:
    project_id, model_id = _project_and_model(client)
    factory = FakeFactory(FakeClient([LlmTimeout()]))

    with _app_with(database_url, tmp_path, factory) as app:
        tested = app.post(f"/projects/{project_id}/models/{model_id}/test")

    assert tested.status_code == 502
    assert tested.json()["detail"] == "upstream model request timed out"


def test_connectivity_test_scopes_the_model_to_the_project(
    client: TestClient, database_url: str, tmp_path: Path
) -> None:
    owner, model_id = _project_and_model(client)
    other = client.post("/projects", json={"name": "电网检修记录"}).json()["id"]
    factory = FakeFactory(FakeClient([]))

    with _app_with(database_url, tmp_path, factory) as app:
        foreign = app.post(f"/projects/{other}/models/{model_id}/test")
        missing = app.post(f"/projects/{uuid4()}/models/{model_id}/test")
        missing_model = app.post(f"/projects/{owner}/models/{uuid4()}/test")

    assert foreign.status_code == 404
    assert foreign.json()["detail"] == f"model {model_id} was not found"
    assert missing.status_code == 404
    assert missing_model.status_code == 404


def test_the_sdk_client_uses_the_fixed_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class CapturingOpenAI:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr("dataset_backend.llm.sdk.OpenAI", CapturingOpenAI)
    model = ProjectModel(
        id=uuid4(),
        project_id=uuid4(),
        name="本地模型",
        base_url="http://localhost:11434/v1",
        api_key="sk-test",
        model_name="qwen2.5",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )

    OpenAiLlmClientFactory().client_for(model)

    assert captured == {
        "base_url": "http://localhost:11434/v1",
        "api_key": "sk-test",
        "timeout": 120.0,
        "max_retries": 2,
    }


def test_the_sdk_request_uses_the_fixed_generation_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    class Completions:
        def create(self, **kwargs: object) -> object:
            calls.append(kwargs)

            class Message:
                content = "OK"

            class Choice:
                message = Message()

            class Response:
                choices = [Choice()]

            return Response()

    class Chat:
        completions = Completions()

    class CapturingOpenAI:
        chat = Chat()

        def __init__(self, **kwargs: object) -> None:
            pass

    monkeypatch.setattr("dataset_backend.llm.sdk.OpenAI", CapturingOpenAI)
    model = ProjectModel(
        id=uuid4(),
        project_id=uuid4(),
        name="本地模型",
        base_url="http://localhost:11434/v1",
        api_key="sk-test",
        model_name="qwen2.5",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    answer = OpenAiLlmClientFactory().client_for(model).complete("你好")

    assert answer == "OK"
    assert calls == [
        {
            "model": "qwen2.5",
            "messages": [{"role": "user", "content": "你好"}],
            "temperature": 0.7,
            "max_tokens": 8192,
        }
    ]


def test_sdk_failures_become_domain_errors() -> None:
    from dataset_backend.llm.sdk import domain_error

    request = httpx.Request("POST", "http://example.test/v1/chat/completions")
    response = httpx.Response(401, request=request)

    timeout = domain_error(openai.APITimeoutError(request=request))
    rejected = domain_error(
        openai.AuthenticationError("unauthorized", response=response, body=None)
    )
    failed = domain_error(
        openai.APIStatusError("server exploded", response=response, body=None)
    )
    unreachable = domain_error(openai.APIConnectionError(request=request))

    assert isinstance(timeout, LlmTimeout)
    assert isinstance(rejected, LlmRejected)
    assert isinstance(failed, LlmUpstreamError)
    assert isinstance(unreachable, LlmUpstreamError)
    assert str(rejected) == "upstream model rejected the request (status 401)"
    assert str(failed) == "upstream model failed (status 401)"
    assert str(unreachable) == "upstream model is unreachable"


def test_llm_http_error_maps_timeouts_for_generation() -> None:
    timed_out = llm_http_error(LlmTimeout(), timeout_status=504)
    failed = llm_http_error(LlmUpstreamError("upstream model failed", 500), timeout_status=504)
    connectivity_timeout = llm_http_error(LlmTimeout(), timeout_status=502)

    assert timed_out.status_code == 504
    assert timed_out.detail == "upstream model request timed out"
    assert failed.status_code == 502
    assert failed.detail == "upstream model failed (status 500)"
    assert connectivity_timeout.status_code == 502
