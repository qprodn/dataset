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

TIMEOUT_SECONDS = 120.0
MAX_RETRIES = 2
TEMPERATURE = 0.7
MAX_TOKENS = 8192


class OpenAiLlmClient:
    """One OpenAI-compatible chat call. The SDK does its own retries."""

    def __init__(self, client: OpenAI, model_name: str) -> None:
        self._client = client
        self._model_name = model_name

    def complete(self, prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
            )
        except Exception as error:
            raise domain_error(error) from error
        content = response.choices[0].message.content
        return "" if content is None else content


class OpenAiLlmClientFactory:
    def client_for(self, model: ProjectModel) -> LlmClient:
        client = OpenAI(
            base_url=model.base_url,
            api_key=model.api_key,
            timeout=TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )
        return OpenAiLlmClient(client, model.model_name)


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
