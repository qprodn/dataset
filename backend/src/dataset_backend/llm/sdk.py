from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from uuid import uuid4

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    OpenAI,
    PermissionDeniedError,
)

from dataset_backend.llm.domain import (
    LlmClient,
    LlmError,
    LlmRejected,
    LlmTimeout,
    LlmUpstreamError,
)
from dataset_backend.model.domain import ProjectModel

if TYPE_CHECKING:
    import httpx

TIMEOUT_SECONDS = 120.0
MAX_RETRIES = 2
TEMPERATURE = 0.7
MAX_TOKENS = 8192
OPENCODE_SESSION_HEADER = "x-opencode-session"
CLIENT_USER_AGENT = "dataset-backend/1.0"


def needs_opencode_session_header(base_url: str) -> bool:
    """OpenCode Go rejects its OpenAI endpoint without a session id (ADR 0024)."""
    parsed = urlsplit(base_url)
    return parsed.hostname == "opencode.ai" and "/go/" in parsed.path


class OpenAiLlmClient:
    """One OpenAI-compatible chat call. The SDK does its own retries."""

    def __init__(
        self, client: OpenAI, model_name: str, *, session_header: bool = False
    ) -> None:
        self._client = client
        self._model_name = model_name
        self._session_header = session_header

    def complete(self, prompt: str) -> str:
        extra_headers = None
        if self._session_header:
            extra_headers = {
                OPENCODE_SESSION_HEADER: str(uuid4()),
                "User-Agent": CLIENT_USER_AGENT,
            }
        try:
            response = self._client.chat.completions.create(
                model=self._model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
                extra_headers=extra_headers,
            )
        except Exception as error:
            raise domain_error(error) from error
        content = response.choices[0].message.content
        return "" if content is None else content


class OpenAiLlmClientFactory:
    def __init__(self, http_client: "httpx.Client | None" = None) -> None:
        self._http_client = http_client

    def client_for(self, model: ProjectModel) -> LlmClient:
        client = OpenAI(
            base_url=model.base_url,
            api_key=model.api_key,
            timeout=TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
            http_client=self._http_client,
        )
        return OpenAiLlmClient(
            client,
            model.model_name,
            session_header=needs_opencode_session_header(model.base_url),
        )


def domain_error(error: Exception) -> LlmError:
    """Turn an SDK error into one of our three; never echo the request or key."""
    if isinstance(error, LlmError):
        return error
    if isinstance(error, APITimeoutError):
        return LlmTimeout()
    if isinstance(error, (AuthenticationError, PermissionDeniedError)):
        return LlmRejected(error.status_code)
    if isinstance(error, APIStatusError):
        return LlmUpstreamError("upstream model failed", error.status_code)
    if isinstance(error, APIConnectionError):
        return LlmUpstreamError("upstream model is unreachable")
    return LlmUpstreamError("upstream model failed")
